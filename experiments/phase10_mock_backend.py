"""Isolated frontend verification backend with mocked AI providers."""

import os
import time

from io import BytesIO
from pathlib import Path

import httpx
import pymupdf

from PIL import Image, ImageDraw

from src import page_pipeline
from src.api import create_app
from src.schemas import MemoryUpdate, PageAnalysis, Scene


root = Path(
    os.environ["BOOKTURES_MOCK_ROOT"]
).resolve()

root.mkdir(parents=True, exist_ok=True)

pdf_path = root / "phase10-test.pdf"


def reject_external_http(*args, **kwargs):

    raise RuntimeError(
        "External HTTP requests are disabled "
        "for frontend verification."
    )


httpx.HTTPTransport.handle_request = reject_external_http

httpx.AsyncHTTPTransport.handle_async_request = reject_external_http


def fake_analyze(text, context):

    time.sleep(2)

    return PageAnalysis(
        scene=Scene(
            characters=[],
            location="Forest",
            objects=[],
            actions=["Rain falling"],
            atmosphere="Quiet",
            visual_focus="A rainy forest",
        ),
        memory_update=MemoryUpdate(
            summary=text,
            characters=[],
            locations=[],
            objects=[],
        ),
        skip_reason=None,
    )


generation_calls = 0


def fake_generate(prompt, *, reference_images=()):

    global generation_calls

    generation_calls += 1

    time.sleep(3)

    # Deliberately fail once to verify resume behavior.
    if generation_calls == 2:

        raise RuntimeError(
            "Simulated illustration generation failure"
        )

    image = Image.new(
        "RGB",
        (768, 1024),
        color=(35, 46, 75),
    )

    draw = ImageDraw.Draw(image)

    draw.text(
        (40, 40),
        "Booktures - Mock Illustration",
        fill="white",
    )

    buffer = BytesIO()

    image.save(buffer, format="PNG")

    return buffer.getvalue()


page_pipeline.analyze_page = fake_analyze

page_pipeline.generate_image = fake_generate


if not pdf_path.exists():

    document = pymupdf.open()

    texts = [
        "Chapter 1",

        "Rain fell quietly across the forest.",

        "The traveler walked along the misty forest path.",

        "Moonlight illuminated the trees beside the bridge.",

        "Chapter 2",
    ]

    for text in texts:

        page = document.new_page()

        page.insert_text(
            (72, 72),
            text,
            fontsize=14,
        )

    document.save(pdf_path)

    document.close()


app = create_app(
    storage_root=root / "books"
)


print(f"Mock test PDF: {pdf_path}")

print(f"Isolated test storage: {root / 'books'}")