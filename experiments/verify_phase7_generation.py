"""Verify Recipe 7 generation using the completed live analysis cache."""

import argparse
import base64
from contextlib import ExitStack
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from shutil import copy2, copytree
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from PIL import Image

from src import image_generator, pipeline
from src.context_manager import ContextManager
from src.page_pipeline import _advance_page_memory, _load_or_analyze, _PageWork
from src.page_preparation import prepare_pages
from src.pipeline_schemas import BookCheckpoint, PipelineConfig
from src.scene_analyzer import validate_page_evidence
from src.storage_manager import get_book_id, is_valid_png, load_json, save_json


PDF_PATH = Path("samples/booktures_sample.pdf")
ANALYSIS_ROOT = Path("storage/phase7_recipe7_analysis")
OUTPUT_ROOT = Path("storage/phase7_recipe7_generation")
ELIGIBLE_PAGES = (1, 2, 3)
TEXT_ONLY_PAGES = (4, 5)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def blocked(*args, **kwargs):
    raise RuntimeError("Unexpected provider operation during Recipe 7 generation verification")


def completed_attempt(source):
    attempts = []
    for path in sorted(source.glob("analysis_experiment/attempts/*/benchmark.json")):
        benchmark = load_json(path)
        if benchmark["status"] == "completed" and benchmark.get("cache_replay_verified") is True:
            attempts.append((path.parent, benchmark))
    require(len(attempts) == 1, "Expected exactly one completed analysis attempt")
    return attempts[0]


def prepare_generation(destination):
    source = ANALYSIS_ROOT / get_book_id(PDF_PATH)
    attempt, benchmark = completed_attempt(source)
    config = PipelineConfig.model_validate(benchmark["configuration"])
    fingerprint = pipeline._configuration_fingerprint(config)
    require(
        pipeline.PIPELINE_RECIPE_VERSION == benchmark["recipe_version"] == 7
        and fingerprint == benchmark["configuration_fingerprint"]
        and source.name == benchmark["book_id"],
        "Local recipe, book or configuration differs from the live analysis",
    )

    # Only copy the production inputs that generation needs. The source stays read-only.
    destination.mkdir(parents=True, exist_ok=False)
    book_dir = destination / source.name
    book_dir.mkdir()
    for name in ("pages.json", "checkpoint.json"):
        copy2(source / name, book_dir / name)
    for name in ("analysis", "pages"):
        copytree(source / name, book_dir / name)

    book = prepare_pages(PDF_PATH, destination, render_dpi=config.render_dpi)
    checkpoint = BookCheckpoint.model_validate(load_json(book_dir / "checkpoint.json"))
    pipeline._validate_checkpoint(checkpoint, book, fingerprint)
    context = ContextManager()
    require(
        not checkpoint.result.pages and checkpoint.context.model_dump(mode="json") == context.snapshot(),
        "Expected the original analysis-only page-zero checkpoint",
    )
    require(book.total_pages == 5, "Expected the five-page sample")
    eligible = []
    analysis_hashes = {}
    recorded = {page["page"]: page for page in benchmark["pages"]}
    with patch("src.page_pipeline.analyze_page", side_effect=blocked):
        for page in book.pages:
            number = page.page_number
            path = book_dir / "analysis" / f"page_{number:03d}.json"
            work = _load_or_analyze(
                page, context.get_context(number, current_text=page.text), path
            )
            validate_page_evidence(work.analysis, page.text)
            require(
                work.generation is None
                and work.input_fingerprint == recorded[number]["input_fingerprint"],
                f"Page {number} analysis did not match its saved input",
            )
            if work.analysis.scene is not None:
                eligible.append(number)
                require(
                    [c.name.strip().casefold() for c in work.analysis.scene.characters] == ["ethan"],
                    f"Page {number} has an unexpected portrait candidate",
                )
            require(
                is_valid_png(page.original_page_path)
                and Path(page.original_page_path).read_bytes()
                == (source / "pages" / Path(page.original_page_path).name).read_bytes(),
                f"Page {number} original render is missing or changed",
            )
            _advance_page_memory(context, page, work.analysis)
            require(
                context.snapshot() == load_json(attempt / f"page_{number:03d}.json")["memory"],
                f"Page {number} replay memory differs from the analysis experiment",
            )
            analysis_hashes[number] = (
                work.input_fingerprint, sha256(work.analysis.model_dump_json().encode()).hexdigest()
            )

    require(tuple(eligible) == ELIGIBLE_PAGES, "The approved eligibility set changed")
    expected_memory = load_json(attempt / "final_memory.json")
    require(context.snapshot() == expected_memory, "Analysis replay final memory differs")
    return book, config, fingerprint, expected_memory, analysis_hashes


def verify_outputs(book, fingerprint, result, memory, analysis_hashes, events):
    book_dir = book.book_dir
    checkpoint = BookCheckpoint.model_validate(load_json(book_dir / "checkpoint.json"))
    pipeline._validate_checkpoint(checkpoint, book, fingerprint)
    require(
        result.is_complete and checkpoint.result == result
        and checkpoint.context.model_dump(mode="json") == memory,
        "Generation checkpoint or final memory differs",
    )
    require(
        tuple(page.page_number for page in result.pages if page.status == "completed") == ELIGIBLE_PAGES
        and tuple(page.page_number for page in result.pages if page.status == "skipped") == TEXT_ONLY_PAGES,
        "Unexpected generation or text-only page status",
    )
    require(
        [event.page_number for event in events if event.stage == "analysis" and event.status == "reused"]
        == list(range(1, 6)),
        "Production did not reuse all five analyses",
    )
    require(
        [(event.page_number, event.status, event.processed_pages) for event in events
         if event.stage == "page" and event.status in {"completed", "skipped"}]
        == [(n, "completed" if n in ELIGIBLE_PAGES else "skipped", n) for n in range(1, 6)],
        "Committed page progress differs from the result",
    )

    reference_dir = book_dir / "character_references"
    manifest = load_json(reference_dir / "portraits.json")
    require(list(manifest["portraits"]) == ["ethan"], "Unexpected portrait manifest")
    used_references = set()
    for page in result.pages:
        n = page.page_number
        path = book_dir / "analysis" / f"page_{n:03d}.json"
        work = _PageWork.model_validate(load_json(path))
        require(
            (work.input_fingerprint, sha256(work.analysis.model_dump_json().encode()).hexdigest())
            == analysis_hashes[n],
            f"Page {n} cached analysis changed",
        )
        require(is_valid_png(page.original_page_path), f"Page {n} original render is unreadable")
        if n in TEXT_ONLY_PAGES:
            require(
                work.generation is None and page.illustration_path is None
                and page.message == work.analysis.skip_reason
                and not (book_dir / "illustrations" / f"page_{n:03d}.png").exists(),
                f"Page {n} should be text-only",
            )
            continue
        require(work.generation is not None, f"Page {n} generation metadata missing")
        references = list(zip(work.generation.reference_files, work.generation.reference_hashes, strict=True))
        require(len(references) == 1, f"Page {n} should reuse one Ethan reference")
        for filename, digest in references:
            used_references.add(filename)
            reference = reference_dir / filename
            require(
                is_valid_png(reference) and sha256(reference.read_bytes()).hexdigest() == digest,
                f"Page {n} portrait reference is unreadable or changed",
            )
    require(len(used_references) == 1, "Eligible illustrations did not share the Ethan portrait")


def verify_generation(destination, *, dry_run):
    book, config, fingerprint, memory, analysis_hashes = prepare_generation(destination)
    calls = {"portrait": 0, "illustration": 0}
    illustrated = set()
    events = []
    active = None
    replaying = False
    send = httpx.HTTPTransport.handle_request
    endpoint = f"/ai/run/{image_generator.MODEL}"
    report = {"mode": "mocked" if dry_run else "live", "cloudflare_operations": calls,
              "groq_operations": 0, "status": "incomplete"}

    if dry_run:
        buffer = BytesIO()
        Image.new("RGB", (16, 16), "white").save(buffer, format="PNG")
        response = {"success": True, "result": {"image": base64.b64encode(buffer.getvalue()).decode()}}

    def guarded_transport(transport, request):
        require(
            not replaying and active is not None and request.method == "POST"
            and request.url.scheme == "https" and request.url.host == "api.cloudflare.com"
            and request.url.path.startswith("/client/v4/accounts/")
            and request.url.path.endswith(endpoint),
            "Network operation outside the permitted Cloudflare image request",
        )
        limit = 1 if active == "portrait" else len(ELIGIBLE_PAGES)
        require(calls[active] < limit, f"Exceeded {active} request budget")
        calls[active] += 1
        if dry_run:
            return httpx.Response(200, json=response)
        return send(transport, request)

    def generate(kind, *args, **kwargs):
        nonlocal active
        require(not replaying and active is None, "Unexpected image generation")
        event = events[-1]
        stage = "portraits" if kind == "portrait" else "illustration"
        require(
            event.stage == stage and event.status == "started"
            and event.page_number in ELIGIBLE_PAGES,
            "Image generation outside the approved page or stage",
        )
        if kind == "portrait":
            require(event.page_number == 1 and calls["portrait"] == 0, "Unexpected portrait request")
        else:
            require(event.page_number not in illustrated, "Repeated illustration request")
            illustrated.add(event.page_number)
        active = kind
        try:
            return image_generator.generate_image(*args, **kwargs)
        finally:
            active = None

    def portrait(*args, **kwargs):
        return generate("portrait", *args, **kwargs)

    def illustration(*args, **kwargs):
        return generate("illustration", *args, **kwargs)

    try:
        with ExitStack() as stack:
            for target in ("src.page_pipeline.analyze_page", "src.llm_client._generate", "src.llm_client.Groq",
                           "httpx.AsyncHTTPTransport.handle_async_request"):
                stack.enter_context(patch(target, side_effect=blocked))
            stack.enter_context(patch.object(httpx.HTTPTransport, "handle_request", guarded_transport))
            stack.enter_context(patch("src.character_references.generate_image", portrait))
            stack.enter_context(patch("src.page_pipeline.generate_image", illustration))
            if dry_run:
                stack.enter_context(patch("src.image_generator._get_credentials", return_value=("offline", "offline")))
            result = pipeline.process_book(PDF_PATH, destination, config=config, on_progress=events.append)
            report["result"] = result.model_dump(mode="json")
            verify_outputs(book, fingerprint, result, memory, analysis_hashes, events)
            require(calls["illustration"] == len(ELIGIBLE_PAGES), "Unexpected number of illustration requests")
            replaying = True
            replay_events = []
            replay = pipeline.process_book(PDF_PATH, destination, config=config, on_progress=replay_events.append)
            require(
                replay == result and any(e.stage == "book" and e.status == "reused" for e in replay_events),
                "Completed-book provider-free cache replay failed",
            )
            report["cache_replay_verified"] = True
            report["cache_replay_events"] = [asdict(e) for e in replay_events]
        report["status"] = "completed"
    finally:
        report["events"] = [asdict(e) for e in events]
        save_json(report, book.book_dir / "generation_verification.json")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--dry-run", action="store_true", help="Use an offline Cloudflare response")
    modes.add_argument("--live", action="store_true", help="Run one separately approved verification")
    args = parser.parse_args()
    if args.dry_run:
        with TemporaryDirectory(prefix="recipe7-generation-dry-", dir="storage") as temporary:
            report = verify_generation(Path(temporary) / "generation", dry_run=True)
    else:
        report = verify_generation(OUTPUT_ROOT, dry_run=False)
    print(f"{report['mode']} generation verified: {report['cloudflare_operations']}, Groq=0")


if __name__ == "__main__":
    main()
