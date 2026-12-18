"""Local-only demo serving previously verified Recipe 7 assets without provider access."""
import os
from contextlib import asynccontextmanager
from pathlib import Path
from shutil import copy2, copytree

import httpx
from fastapi import FastAPI
from starlette.staticfiles import StaticFiles

from src.api import create_app
from src.book_repository import BookRepository
from src.storage_manager import get_book_id, load_json, save_json
from src.upload_manager import UploadManager

root = Path(os.environ["BOOKTURES_DEMO_ROOT"]).resolve()
sample = Path("samples/booktures_sample.pdf")
book_id = get_book_id(sample)
historical = Path("storage/phase7_recipe7_generation") / book_id


def blocked(*args, **kwargs):
    raise RuntimeError("External provider calls are disabled in the cached-artifact demonstration")


httpx.HTTPTransport.handle_request = blocked
httpx.AsyncHTTPTransport.handle_async_request = blocked

if root.exists():
    raise RuntimeError("Choose a new empty demonstration directory")
repository = BookRepository(root)
with sample.open("rb") as stream:
    UploadManager(repository).save(stream, "The Forgotten Temple.pdf")
destination = root / book_id
for filename in ("pages.json",):
    copy2(historical / filename, destination / filename)
for name in ("pages", "analysis", "illustrations", "character_references"):
    copytree(historical / name, destination / name)
checkpoint = load_json(historical / "checkpoint.json")
for page in checkpoint["result"]["pages"]:
    number = page["page_number"]
    page["original_page_path"] = str(destination / "pages" / f"page_{number:03d}.png")
    if page["illustration_path"]:
        page["illustration_path"] = str(destination / "illustrations" / f"page_{number:03d}.png")
save_json(checkpoint, destination / "checkpoint.json")
repository.sync_checkpoint(book_id)
api = create_app(root)


@asynccontextmanager
async def lifespan(_app):
    async with api.router.lifespan_context(api):
        yield


app = FastAPI(lifespan=lifespan)
app.mount("/api", api)
app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="frontend")
