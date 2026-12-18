"""Phase 11 paired evaluation. Default is an offline artifact audit; live requires explicit budgets."""
import argparse
import json
import logging
from functools import partial
from pathlib import Path
from time import perf_counter, sleep
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from PIL import Image
from src import image_generator, llm_client
from src.character_references import CharacterReferenceManager
from src.context_manager import ContextManager
from src.page_pipeline import _advance_page_memory
from src.prompt_builder import build_contextual_prompt
from src.scene_analyzer import analyze_page, validate_page_evidence
from src.schemas import PageAnalysis
from src.storage_manager import save_json, save_image

DATASET = Path(__file__).with_name("phase11_dataset.json")


def audit() -> None:
    root = Path("storage/phase7_recipe7_generation")
    directory, = root.glob("*/generation_verification.json")
    data = json.loads(directory.read_text(encoding="utf-8"))
    for image in directory.parent.rglob("*.png"):
        with Image.open(image) as decoded:
            decoded.verify()
    events = data["events"]
    print(json.dumps({"status": data["status"], "cloudflare_operations": data["cloudflare_operations"],
                      "groq_operations": data["groq_operations"], "cache_replay_verified": data["cache_replay_verified"],
                      "completed_stages": [e for e in events if e["status"] == "completed"]}, indent=2))


class Metrics(logging.Handler):
    def __init__(self):
        super().__init__()
        self.rows = []

    def emit(self, record):
        if hasattr(record, "groq_request_metrics"):
            self.rows.append(record.groq_request_metrics)


def evaluate(output: Path, *, live: bool, groq_limit: int, cloudflare_limit: int) -> None:
    books = json.loads(DATASET.read_text(encoding="utf-8-sig"))["books"]
    output.mkdir(parents=True, exist_ok=False)
    counts = {"groq": 0, "cloudflare": 0}
    metrics = Metrics()
    logger = logging.getLogger("src.llm_client")
    previous_level = logger.level
    logger.addHandler(metrics)
    logger.setLevel(logging.INFO)
    transport = httpx.HTTPTransport.handle_request
    last_groq = None

    def guard(self, request):
        nonlocal last_groq
        if not live:
            raise RuntimeError("Offline run blocked HTTP")
        if request.method != "POST" or request.url.scheme != "https":
            raise RuntimeError("Unexpected network operation")
        if request.url.host == "api.groq.com" and request.url.path.endswith("/chat/completions"):
            provider, limit = "groq", groq_limit
        elif request.url.host == "api.cloudflare.com" and request.url.path.endswith("/ai/run/" + image_generator.MODEL):
            provider, limit = "cloudflare", cloudflare_limit
        else:
            raise RuntimeError("Unexpected provider endpoint")
        if counts[provider] >= limit:
            raise RuntimeError("Provider request budget exhausted")
        if provider == "groq":
            if last_groq is not None:
                sleep(max(0, 65 - (perf_counter() - last_groq)))
            last_groq = perf_counter()
        counts[provider] += 1
        save_json(counts, output / "requests.json")
        return transport(self, request)

    def no_async(*args, **kwargs):
        raise RuntimeError("Unexpected asynchronous network operation")

    try:
        with patch.object(httpx.HTTPTransport, "handle_request", guard), patch.object(
            httpx.AsyncHTTPTransport, "handle_async_request", no_async
        ), patch.object(llm_client, "Groq", partial(llm_client.Groq, max_retries=0)):
            for book in books:
                for variant in ("page_only", "contextual"):
                    memory = ContextManager()
                    folder = output / book["id"] / variant
                    folder.mkdir(parents=True)
                    references = CharacterReferenceManager(folder / "portraits", max_portraits=2)
                    for number, record in enumerate(book["pages"], 1):
                        text = record["text"]
                        context = memory.get_context(number, current_text=text) if variant == "contextual" else "{}"
                        before = perf_counter()
                        if not live:
                            analysis = PageAnalysis(scene=None, memory_update=None, skip_reason="offline rehearsal")
                        else:
                            analysis = analyze_page(text, context)
                            validate_page_evidence(analysis, text)
                        row = {"page": number, "analysis": analysis.model_dump(mode="json"),
                               "analysis_seconds": perf_counter() - before,
                               "expected_eligibility": record["eligible"], "criteria": record["criteria"],
                               "actual_eligibility": analysis.scene is not None}
                        if variant == "contextual":
                            _advance_page_memory(memory, SimpleNamespace(page_number=number, text=text), analysis)
                            row["memory"] = memory.snapshot()
                        save_json(row, folder / f"page_{number:03d}.json")
                        if analysis.scene is not None and live:
                            prompt = build_contextual_prompt(analysis.scene)
                            start = perf_counter()
                            save_image(image_generator.generate_image(prompt), folder / f"page_{number:03d}_unconditioned.png")
                            row["unconditioned_seconds"] = perf_counter() - start
                            if variant == "contextual":
                                start = perf_counter()
                                selection = references.prepare(analysis.scene, number)
                                conditioned = prompt + ("\n\n" + selection.instructions if selection.instructions else "")
                                save_image(image_generator.generate_image(conditioned, reference_images=selection.load_images()),
                                           folder / f"page_{number:03d}_conditioned.png")
                                row["conditioned_seconds_including_portrait"] = perf_counter() - start
                                row["references"] = [p.name for p in selection.paths]
                            save_json(row, folder / f"page_{number:03d}.json")
    finally:
        logger.removeHandler(metrics)
        logger.setLevel(previous_level)
        save_json({"mode": "live" if live else "offline rehearsal", "requests": counts,
                   "groq_metrics": metrics.rows}, output / "operations.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--groq-limit", type=int, default=0)
    parser.add_argument("--cloudflare-limit", type=int, default=0)
    args = parser.parse_args()
    if args.audit:
        audit()
        return
    if args.output is None or (args.live and (args.groq_limit <= 0 or args.cloudflare_limit <= 0)):
        parser.error("Provide a new output directory and explicit positive limits for live mode")
    evaluate(args.output, live=args.live, groq_limit=args.groq_limit, cloudflare_limit=args.cloudflare_limit)


if __name__ == "__main__":
    main()
