import os
import json

from hashlib import sha256
from pathlib import Path

from dotenv import load_dotenv

from src.pipeline_schemas import (
    PipelineConfig,
    PageResult,
    BookResult,
    BookCheckpoint
)

from src.page_preparation import (
    PreparedBook,
    prepare_pages
)

from src.context_manager import (
    ContextManager,
    MAX_CONTEXT_CHARS,
    MAX_PREVIOUS_PAGE_CHARS,
    MAX_SUMMARY_CHARS
)

from src.character_references import (
    CharacterReferenceManager,
    PORTRAIT_RECIPE_VERSION,
    DEFAULT_REFERENCE_LIMIT
)

from src.image_generator import (
    MODEL,
    WIDTH,
    HEIGHT,
    REFERENCE_SIZE
)

from src.art_style import DEFAULT_ART_STYLE
from src.page_pipeline import process_page
from src.book_repository import BookRepository

from src.storage_manager import (
    save_json,
    load_json,
    is_valid_png,
    get_book_id,
    storage_operation,
)

from time import perf_counter

from src.progress import (
    ProgressReporter,
    ProgressCallback
)


PIPELINE_RECIPE_VERSION = 7


def _configuration_fingerprint(
    config: PipelineConfig,
    *,
    recipe_version: int | None = None,
) -> str:
    """Identify the processing configuration."""

    load_dotenv()

    settings = {
        "recipe_version": PIPELINE_RECIPE_VERSION if recipe_version is None else recipe_version,

        "pipeline_config": config.model_dump(mode="json"),

        "llm_model": os.getenv("GROQ_MODEL"),
        "llm_base_url": os.getenv("GROQ_BASE_URL", "https://api.groq.com"),

        "image_model": MODEL,

        "image_width": WIDTH,

        "image_height": HEIGHT,

        "reference_size": REFERENCE_SIZE,

        "reference_limit": DEFAULT_REFERENCE_LIMIT,

        "portrait_recipe_version": PORTRAIT_RECIPE_VERSION,

        "art_style": DEFAULT_ART_STYLE.to_prompt(),

        "max_context_chars": MAX_CONTEXT_CHARS,

        "max_previous_page_chars": MAX_PREVIOUS_PAGE_CHARS,

        "max_summary_chars": MAX_SUMMARY_CHARS
    }

    serialized = json.dumps(
        settings,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    )

    return sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def get_configuration_fingerprint(
    config: PipelineConfig | None = None,
) -> str:
    """Return the current production pipeline configuration fingerprint."""

    if config is None:
        config = PipelineConfig()

    return _configuration_fingerprint(config)


def _ensure_fresh_processing(book_dir: Path) -> None:
    """Reject existing AI artifacts without a checkpoint."""

    directories = (
        "analysis",
        "illustrations",
        "character_references"
    )

    for directory in directories:

        if (book_dir / directory).exists():

            raise ValueError(
                "Existing AI processing artifacts detected "
                "without a book checkpoint. "
                "Use a fresh storage root or restore "
                "the original checkpoint."
            )


def _save_checkpoint(
    checkpoint_path: Path,
    configuration: str,
    result: BookResult,
    context_manager: ContextManager
) -> None:
    """Atomically persist results and narrative memory."""

    checkpoint = BookCheckpoint(
        configuration=configuration,
        result=result,
        context=context_manager.snapshot()
    )

    save_json(
        checkpoint.model_dump(mode="json"),
        checkpoint_path
    )


def _validate_checkpoint(
    checkpoint: BookCheckpoint,
    book: PreparedBook,
    configuration: str
) -> None:
    """Validate checkpoint identity and committed outputs."""

    if checkpoint.configuration != configuration:

        raise ValueError(
            "Book checkpoint configuration mismatch"
        )

    result = checkpoint.result

    if (
        result.book_id != book.book_id
        or result.total_pages != book.total_pages
    ):

        raise ValueError(
            "Checkpoint does not match the current book"
        )

    for page_result in result.pages:

        prepared_page = book.pages[
            page_result.page_number - 1
        ]

        original = Path(
            prepared_page.original_page_path
        ).resolve()

        if (
            page_result.original_page_path is None
            or Path(
                page_result.original_page_path
            ).resolve() != original
        ):

            raise ValueError(
                "Checkpoint original page path mismatch"
            )

        if page_result.status == "completed":

            expected_path = (
                book.book_dir
                / "illustrations"
                / f"page_{page_result.page_number:03d}.png"
            ).resolve()

            actual_path = Path(
                page_result.illustration_path
            ).resolve()

            if actual_path != expected_path:

                raise ValueError(
                    "Checkpoint illustration path mismatch"
                )

            if not is_valid_png(actual_path):

                raise ValueError(
                    "Completed illustration missing or corrupt: "
                    f"page {page_result.page_number}"
                )



def _process_book(
    pdf_path: str | Path,
    storage_root: str | Path = "storage/books",
    *,
    config: PipelineConfig | None = None,
    resume: bool = True,
    on_progress: ProgressCallback | None = None
) -> BookResult:
    """Process or resume a PDF illustration pipeline."""

    if config is None:
        config = PipelineConfig()

    reporter = ProgressReporter(on_progress)

    reporter.emit("book", "started")

    try:

        # ==========================================
        # 1. PDF preparation
        # ==========================================

        with reporter.stage("preparation"):

            repository = BookRepository(storage_root)

            if Path(pdf_path).is_file():

                repository.assert_processing_allowed(
                    get_book_id(pdf_path)
                )

            book = prepare_pages(
                pdf_path,
                storage_root,
                render_dpi=config.render_dpi
            )

            reporter.book_id = book.book_id
            reporter.total_pages = book.total_pages

        configuration = _configuration_fingerprint(
            config
        )

        checkpoint_path = (
            book.book_dir / "checkpoint.json"
        )

        checkpoint = None

        # ==========================================
        # 2. Restore existing processing state
        # ==========================================

        with reporter.stage("restore"):

            if checkpoint_path.exists():

                if not resume:

                    raise ValueError(
                        "Existing checkpoint detected "
                        "while resume is disabled"
                    )

                try:

                    checkpoint = BookCheckpoint.model_validate(
                        load_json(checkpoint_path)
                    )

                except ValueError as error:

                    raise ValueError(
                        "Invalid book checkpoint"
                    ) from error

                _validate_checkpoint(
                    checkpoint,
                    book,
                    configuration
                )

                context_manager = ContextManager.from_snapshot(
                    checkpoint.context.model_dump(
                        mode="json"
                    )
                )

                results = [
                    page
                    for page in checkpoint.result.pages
                    if page.status != "failed"
                ]

            else:

                _ensure_fresh_processing(
                    book.book_dir
                )

                context_manager = ContextManager()

                results = []

            # Register the book only after existing
            # Phase 7 compatibility checks succeed.

            repository.register_book(
                book,
                Path(pdf_path).name,
                configuration,
            )

            checkpoint_digest = None

            if checkpoint is not None:

                # Reconcile SQLite before resuming or
                # returning a completed cached book.

                checkpoint_digest = repository.sync_checkpoint(
                    book.book_id
                )

                reporter.processed_pages = len(results)

            else:

                registered_book = repository.get_book(
                    book.book_id
                )

                if (
                    registered_book["checkpoint_digest"]
                    is not None

                    or registered_book["status"]
                    != "pending"
                ):

                    raise ValueError(
                        "Database contains committed state "
                        "but the book checkpoint is missing"
                    )

        # Return immediately for completed books.
        if (
            checkpoint is not None
            and checkpoint.result.is_complete
        ):

            reporter.emit("book", "reused")
            reporter.emit("book", "completed")

            return checkpoint.result

        # ==========================================
        # 3. Persist initial checkpoint
        # ==========================================

        if checkpoint is None:

            with reporter.stage("checkpoint"):

                initial_result = BookResult(
                    book_id=book.book_id,
                    total_pages=book.total_pages,
                    pages=[]
                )

                _save_checkpoint(
                    checkpoint_path,
                    configuration,
                    initial_result,
                    context_manager
                )

                checkpoint_digest = repository.sync_checkpoint(
                    book.book_id
                )

        # ==========================================
        # 4. Initialize portrait management
        # ==========================================

        with reporter.stage("references_init"):

            reference_manager = CharacterReferenceManager(
                reference_dir=(
                    book.book_dir
                    / "character_references"
                ),
                max_portraits=config.max_portraits
            )

        # ==========================================
        # 5. Sequential page processing
        # ==========================================

        remaining_pages = book.pages[len(results):]

        for page in remaining_pages:

            reporter.page_number = page.page_number

            reporter.failure_stage = None

            page_started_at = perf_counter()

            reporter.emit("page", "started")

            try:

                result = process_page(
                    page,
                    context_manager,
                    reference_manager,
                    book.book_dir,
                    reporter=reporter
                )

            except Exception as error:

                error_type = type(error).__name__

                failed = PageResult(
                    page_number=page.page_number,
                    status="failed",
                    original_page_path=page.original_page_path,
                    message=(
                        "Page processing failed: "
                        f"{error_type}"
                    ),
                    failure_stage=(
                        reporter.failure_stage or "page"
                    ),
                    error_type=error_type
                )

                partial_result = BookResult(
                    book_id=book.book_id,
                    total_pages=book.total_pages,
                    pages=[*results, failed]
                )

                with reporter.stage("checkpoint"):

                    _save_checkpoint(
                        checkpoint_path,
                        configuration,
                        partial_result,
                        context_manager
                    )

                    checkpoint_digest = repository.sync_checkpoint(
                        book.book_id,
                        previous_digest=checkpoint_digest,
                    )

                reporter.emit(
                    "page",
                    "failed",
                    duration=(
                        perf_counter() - page_started_at
                    ),
                    error_type=error_type
                )

                reporter.emit(
                    "book",
                    "failed",
                    error_type=error_type
                )

                return partial_result

            # ==========================================
            # 6. Commit successful page
            # ==========================================

            results.append(result)

            with reporter.stage("checkpoint"):

                current_result = BookResult(
                    book_id=book.book_id,
                    total_pages=book.total_pages,
                    pages=results
                )

                _save_checkpoint(
                    checkpoint_path,
                    configuration,
                    current_result,
                    context_manager
                )

                checkpoint_digest = repository.sync_checkpoint(
                    book.book_id,
                    previous_digest=checkpoint_digest,
                )

                # Report progress only after both the
                # authoritative checkpoint and its SQLite
                # projection have been persisted.
                reporter.processed_pages = (
                    current_result.processed_pages
                )

            reporter.emit(
                "page",
                result.status,
                duration=(
                    perf_counter() - page_started_at
                )
            )

        # ==========================================
        # 7. Final processing outcome
        # ==========================================

        final_result = BookResult(
            book_id=book.book_id,
            total_pages=book.total_pages,
            pages=results
        )

        reporter.page_number = None

        reporter.emit("book", "completed")

        return final_result

    except Exception as error:

        reporter.emit(
            "book",
            "failed",
            error_type=type(error).__name__
        )

        raise



def process_book(
    pdf_path: str | Path,
    storage_root: str | Path = "storage/books",
    *,
    config: PipelineConfig | None = None,
    resume: bool = True,
    on_progress: ProgressCallback | None = None,
) -> BookResult:
    """Process a book under an exclusive storage operation lock."""

    with storage_operation(storage_root):

        return _process_book(
            pdf_path,
            storage_root,
            config=config,
            resume=resume,
            on_progress=on_progress,
        )
