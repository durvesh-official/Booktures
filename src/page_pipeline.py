import json

from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas import MemoryUpdate, PageAnalysis
from src.page_preparation import PreparedPage
from src.pipeline_schemas import PageResult
from src.context_manager import ContextManager
from src.character_references import CharacterReferenceManager
from src.scene_analyzer import analyze_page
from src.prompt_builder import build_contextual_prompt
from src.image_generator import generate_image
from src.progress import ProgressReporter

from src.storage_manager import (
    save_image,
    save_json,
    load_json,
    is_valid_png
)


class _GenerationMetadata(BaseModel):
    """Metadata recorded before illustration generation."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    prompt: str = Field(min_length=1)

    reference_files: list[str]

    reference_hashes: list[str]


class _PageWork(BaseModel):
    """Persistent intermediate state of a narrative page."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    version: Literal[1] = 1

    input_fingerprint: str = Field(
        pattern=r"^[0-9a-f]{64}$"
    )

    analysis: PageAnalysis

    generation: _GenerationMetadata | None = None


def _input_fingerprint(
    page: PreparedPage,
    context: str
) -> str:
    """Identify the exact inputs used for page analysis."""

    data = {
        "page_number": page.page_number,
        "text": page.text,
        "context": context
    }

    serialized = json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    )

    return sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def _load_or_analyze(
    page: PreparedPage,
    context: str,
    analysis_path: Path
) -> _PageWork:
    """Reuse validated analysis or perform a new LLM request."""

    fingerprint = _input_fingerprint(
        page,
        context
    )

    if analysis_path.exists():

        work = _PageWork.model_validate(
            load_json(analysis_path)
        )

        if work.input_fingerprint != fingerprint:

            raise ValueError(
                "Cached analysis input mismatch"
            )

        return work

    analysis = analyze_page(
        page.text,
        context
    )

    work = _PageWork(
        input_fingerprint=fingerprint,
        analysis=analysis
    )

    save_json(
        work.model_dump(mode="json"),
        analysis_path
    )

    return work



def _advance_page_memory(
    context_manager: ContextManager,
    page: PreparedPage,
    analysis: PageAnalysis | None,
) -> None:
    """Apply the same end-of-page memory for analysis and generation."""
    if analysis is None or (analysis.memory_update is None and not analysis.issues):
        context_manager.skip_page(page.page_number)
        return

    update = analysis.memory_update
    if update is None:
        update = MemoryUpdate(summary="", characters=[], locations=[], objects=[])
    context_manager.advance(
        page.page_number,
        page.text,
        update,
        holder_locations=analysis.holder_locations,
        uncertain_objects=[item.entity for item in analysis.issues if item.scope == "object"],
        uncertain_holders=[item.entity for item in analysis.issues if item.scope == "holder"],
        preserve_summary=analysis.memory_update is None or any(
            item.scope in {"character", "location", "object", "holder"}
            for item in analysis.issues
        ),
    )


def process_page(
    page: PreparedPage,
    context_manager: ContextManager,
    reference_manager: CharacterReferenceManager,
    book_dir: str | Path,
    *,
    reporter: ProgressReporter | None = None
) -> PageResult:
    """Process or resume one page chronologically."""

    if reporter is None:
        reporter = ProgressReporter()

    book_dir = Path(book_dir)

    page_number = page.page_number

    reporter.page_number = page_number

    analysis_path = (
        book_dir
        / "analysis"
        / f"page_{page_number:03d}.json"
    )

    illustration_path = (
        book_dir
        / "illustrations"
        / f"page_{page_number:03d}.png"
    )

    # ==========================================
    # 1. Deterministic eligibility
    # ==========================================

    with reporter.stage("eligibility"):

        should_analyze = page.should_analyze

        if not should_analyze:

            if (
                analysis_path.exists()
                or illustration_path.exists()
            ):

                raise ValueError(
                    "Unexpected AI artifacts for skipped page"
                )

    if not should_analyze:

        with reporter.stage("memory"):

            result = PageResult(
                page_number=page_number,
                status="skipped",
                original_page_path=page.original_page_path,
                message=page.skip_reason
            )

            _advance_page_memory(context_manager, page, None)

        return result

    # ==========================================
    # 2. Narrative context retrieval
    # ==========================================

    with reporter.stage("context"):

        context = context_manager.get_context(
            page_number,
            current_text=page.text
        )

    # ==========================================
    # 3. Contextual page analysis
    # ==========================================

    with reporter.stage("analysis"):

        if (
            illustration_path.exists()
            and not analysis_path.exists()
        ):

            raise ValueError(
                "Illustration exists without cached analysis"
            )

        reused_analysis = analysis_path.exists()

        work = _load_or_analyze(
            page,
            context,
            analysis_path
        )

        analysis = work.analysis

    if reused_analysis:

        reporter.emit("analysis", "reused")

    # ==========================================
    # 4. LLM-based illustration eligibility
    # ==========================================

    if analysis.scene is None:

        with reporter.stage("eligibility"):

            if (
                work.generation is not None
                or illustration_path.exists()
            ):

                raise ValueError(
                    "Unexpected illustration for skipped page"
                )

            result = PageResult(
                page_number=page_number,
                status="skipped",
                original_page_path=page.original_page_path,
                message=analysis.skip_reason
            )

        with reporter.stage("memory"):

            _advance_page_memory(context_manager, page, analysis)

        return result

    # ==========================================
    # 5. Illustration cache validation
    # ==========================================

    with reporter.stage("illustration_cache"):

        if (
            illustration_path.exists()
            and work.generation is None
        ):

            raise ValueError(
                "Illustration exists without generation metadata"
            )

        cached_illustration = is_valid_png(
            illustration_path
        )

    if cached_illustration:

        reporter.emit("illustration", "reused")

    else:

        # ==========================================
        # 6. Artistic prompt construction
        # ==========================================

        with reporter.stage("prompt"):

            prompt = build_contextual_prompt(
                analysis.scene
            )

        # ==========================================
        # 7. Character portrait preparation
        # ==========================================

        with reporter.stage("portraits"):

            selection = reference_manager.prepare(
                analysis.scene,
                page_number
            )

            if selection.instructions:

                prompt += (
                    "\n\n"
                    + selection.instructions
                )

            reference_images = selection.load_images()

        # ==========================================
        # 8. Illustration generation and storage
        # ==========================================

        with reporter.stage("illustration"):

            work.generation = _GenerationMetadata(
                prompt=prompt,
                reference_files=[
                    path.name
                    for path in selection.paths
                ],
                reference_hashes=[
                    sha256(image).hexdigest()
                    for image in reference_images
                ]
            )

            save_json(
                work.model_dump(mode="json"),
                analysis_path
            )

            image_bytes = generate_image(
                prompt,
                reference_images=reference_images
            )

            save_image(
                image_bytes,
                illustration_path
            )

            if not is_valid_png(illustration_path):

                raise RuntimeError(
                    "Generated illustration is invalid"
                )

    # ==========================================
    # 9. Narrative memory update
    # ==========================================

    with reporter.stage("memory"):

        result = PageResult(
            page_number=page_number,
            status="completed",
            original_page_path=page.original_page_path,
            illustration_path=str(illustration_path)
        )

        _advance_page_memory(context_manager, page, analysis)

    return result
