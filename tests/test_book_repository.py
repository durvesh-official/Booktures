from pathlib import Path

import pytest

from PIL import Image

from src.book_repository import BookRepository
from src.context_manager import ContextManager

from src.page_preparation import (
    PreparedBook,
    PreparedPage,
)

from src.pipeline_schemas import (
    BookCheckpoint,
    BookResult,
    PageResult,
)

from src.storage_manager import save_json

from src.schemas import (
    Character,
    MemoryUpdate,
    PageAnalysis,
    Scene,
)


BOOK_ID = "a" * 64
CONFIGURATION = "b" * 64
INPUT_FINGERPRINT = "c" * 64


def make_png(path, color="white"):

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    Image.new(
        "RGB",
        (32, 32),
        color=color,
    ).save(path)

    return path


@pytest.fixture
def repository(tmp_path):

    return BookRepository(
        tmp_path / "books"
    )


@pytest.fixture
def book(repository):

    book_dir = (
        repository.storage_root / BOOK_ID
    )

    pages = []

    for number in range(1, 4):

        path = make_png(
            book_dir
            / "pages"
            / f"page_{number:03d}.png"
        )

        pages.append(
            PreparedPage(
                page_number=number,
                text=f"Narrative page {number}",
                original_page_path=str(path),
            )
        )

    return PreparedBook(
        book_id=BOOK_ID,
        book_dir=book_dir,
        pages=tuple(pages),
    )


@pytest.fixture
def registered(repository, book):

    repository.register_book(
        book,
        "sample.pdf",
        CONFIGURATION,
    )

    return repository


def make_completed_page(book, number=1):

    illustration = make_png(
        book.book_dir
        / "illustrations"
        / f"page_{number:03d}.png",
        color="blue",
    )

    analysis = PageAnalysis(
        scene=Scene(
            characters=[],
            location="Forest",
            objects=[],
            actions=["Walking"],
            atmosphere="Quiet",
            visual_focus="Forest path",
        ),
        memory_update=MemoryUpdate(
            summary="A forest path",
            characters=[],
            locations=[],
            objects=[],
        ),
        skip_reason=None,
    )

    save_json(
        {
            "version": 1,
            "input_fingerprint": INPUT_FINGERPRINT,
            "analysis": analysis.model_dump(
                mode="json"
            ),
            "generation": {
                "prompt": "A quiet forest path",
                "reference_files": [],
                "reference_hashes": [],
            },
        },
        book.book_dir
        / "analysis"
        / f"page_{number:03d}.json",
    )

    return PageResult(
        page_number=number,
        status="completed",
        original_page_path=(
            book.pages[number - 1].original_page_path
        ),
        illustration_path=str(illustration),
    )


def make_skipped_page(book, number):

    return PageResult(
        page_number=number,
        status="skipped",
        original_page_path=(
            book.pages[number - 1].original_page_path
        ),
        message="Intentional text-only fallback",
    )


def make_failed_page(book, number):

    return PageResult(
        page_number=number,
        status="failed",
        original_page_path=(
            book.pages[number - 1].original_page_path
        ),
        message="Page processing failed",
        failure_stage="illustration",
        error_type="RuntimeError",
    )


def write_checkpoint(book, results):

    context = ContextManager()

    for page in results:

        if page.status == "failed":
            break

        if page.page_number == 1:

            context.advance(
                1,
                "Ethan walked through the forest.",
                MemoryUpdate(
                    summary="Ethan entered the forest.",
                    characters=[
                        Character(
                            name="Ethan",
                            appearance="Dark hair",
                        )
                    ],
                    locations=[],
                    objects=[],
                ),
            )

        else:

            context.skip_page(
                page.page_number
            )

    checkpoint = BookCheckpoint(
        configuration=CONFIGURATION,
        result=BookResult(
            book_id=book.book_id,
            total_pages=book.total_pages,
            pages=results,
        ),
        context=context.snapshot(),
    )

    save_json(
        checkpoint.model_dump(mode="json"),
        book.book_dir / "checkpoint.json",
    )

    return checkpoint


# ==========================================
# Book and page metadata
# ==========================================

def test_register_book(registered):

    book = registered.get_book(BOOK_ID)

    assert book["book_id"] == BOOK_ID
    assert book["source_name"] == "sample.pdf"
    assert book["total_pages"] == 3
    assert book["configuration"] == CONFIGURATION
    assert book["status"] == "pending"


def test_duplicate_registration(registered, book):

    registered.register_book(
        book,
        "another_name.pdf",
        CONFIGURATION,
    )

    assert len(registered.list_books()) == 1

    assert len(
        registered.get_pages(BOOK_ID)
    ) == 3

    assert registered.get_book(
        BOOK_ID
    )["source_name"] == "sample.pdf"


def test_registration_configuration_mismatch(
    registered,
    book,
):

    with pytest.raises(
        ValueError,
        match="configuration mismatch",
    ):

        registered.register_book(
            book,
            "sample.pdf",
            "d" * 64,
        )


def test_ordered_pending_pages(registered):

    pages = registered.get_pages(BOOK_ID)

    assert [
        page["page_number"]
        for page in pages
    ] == [1, 2, 3]

    assert all(
        page["status"] == "pending"
        for page in pages
    )

    assert all(
        page["result"] is None
        for page in pages
    )

    assert pages[0]["original_path"] == (
        "pages/page_001.png"
    )


def test_unknown_book(repository):

    assert repository.get_book(BOOK_ID) is None

    assert repository.get_pages(BOOK_ID) == []

    assert repository.get_memory(BOOK_ID) is None


def test_initial_memory_is_absent(registered):

    assert registered.get_memory(BOOK_ID) is None


# ==========================================
# Checkpoints and narrative memory
# ==========================================

def test_initial_checkpoint_sync(
    registered,
    book,
):

    checkpoint = write_checkpoint(book, [])

    registered.sync_checkpoint(BOOK_ID)

    assert registered.get_book(
        BOOK_ID
    )["status"] == "pending"

    assert registered.get_memory(
        BOOK_ID
    ) == checkpoint.context


def test_partial_checkpoint_sync(
    registered,
    book,
):

    completed = make_completed_page(book)

    checkpoint = write_checkpoint(
        book,
        [completed],
    )

    registered.sync_checkpoint(BOOK_ID)

    assert registered.get_book(
        BOOK_ID
    )["status"] == "partial"

    assert [
        page["status"]
        for page in registered.get_pages(BOOK_ID)
    ] == [
        "completed",
        "pending",
        "pending",
    ]

    assert registered.get_memory(
        BOOK_ID
    ) == checkpoint.context


def test_text_only_page_persistence(
    registered,
    book,
):

    checkpoint = write_checkpoint(
        book,
        [
            make_completed_page(book),
            make_skipped_page(book, 2),
        ],
    )

    registered.sync_checkpoint(BOOK_ID)

    pages = registered.get_pages(BOOK_ID)

    assert pages[1]["status"] == "skipped"

    assert pages[1]["result"]["message"] == (
        "Intentional text-only fallback"
    )

    assert pages[1]["result"]["illustration_path"] is None

    assert registered.get_memory(
        BOOK_ID
    ) == checkpoint.context

    assert registered.get_memory(
        BOOK_ID
    ).through_page == 2


def test_failed_page_persistence(
    registered,
    book,
):

    write_checkpoint(
        book,
        [
            make_completed_page(book),
            make_failed_page(book, 2),
        ],
    )

    registered.sync_checkpoint(BOOK_ID)

    pages = registered.get_pages(BOOK_ID)

    assert registered.get_book(
        BOOK_ID
    )["status"] == "failed"

    assert pages[1]["status"] == "failed"

    assert pages[1]["result"]["failure_stage"] == (
        "illustration"
    )

    assert registered.get_memory(
        BOOK_ID
    ).through_page == 1


def test_completed_book_persistence(
    registered,
    book,
):

    checkpoint = write_checkpoint(
        book,
        [
            make_completed_page(book),
            make_skipped_page(book, 2),
            make_skipped_page(book, 3),
        ],
    )

    registered.sync_checkpoint(BOOK_ID)

    reopened = BookRepository(
        registered.storage_root
    )

    assert reopened.get_book(
        BOOK_ID
    )["status"] == "completed"

    assert reopened.get_memory(
        BOOK_ID
    ) == checkpoint.context

    assert len(reopened.get_pages(BOOK_ID)) == 3


def test_checkpoint_sync_is_idempotent(
    registered,
    book,
):

    write_checkpoint(
        book,
        [make_completed_page(book)],
    )

    registered.sync_checkpoint(BOOK_ID)

    first_pages = registered.get_pages(BOOK_ID)

    first_memory = registered.get_memory(BOOK_ID)

    registered.sync_checkpoint(BOOK_ID)

    assert registered.get_pages(
        BOOK_ID
    ) == first_pages

    assert registered.get_memory(
        BOOK_ID
    ) == first_memory


def test_sync_recovers_stale_database(
    registered,
    book,
):

    write_checkpoint(
        book,
        [make_completed_page(book)],
    )

    registered.sync_checkpoint(BOOK_ID)

    completed = make_completed_page(book)

    checkpoint = write_checkpoint(
        book,
        [
            completed,
            make_skipped_page(book, 2),
        ],
    )

    # Simulate a crash after JSON checkpoint persistence
    # but before SQLite synchronization.

    assert registered.get_memory(
        BOOK_ID
    ).through_page == 1

    reopened = BookRepository(
        registered.storage_root
    )

    reopened.sync_checkpoint(BOOK_ID)

    assert reopened.get_memory(
        BOOK_ID
    ) == checkpoint.context

    assert reopened.get_pages(
        BOOK_ID
    )[1]["status"] == "skipped"


def test_sync_removes_previous_failed_status(
    registered,
    book,
):

    completed = make_completed_page(book)

    write_checkpoint(
        book,
        [
            completed,
            make_failed_page(book, 2),
        ],
    )

    registered.sync_checkpoint(BOOK_ID)

    write_checkpoint(
        book,
        [
            completed,
            make_skipped_page(book, 2),
        ],
    )

    registered.sync_checkpoint(BOOK_ID)

    assert registered.get_book(
        BOOK_ID
    )["status"] == "partial"

    result = registered.get_pages(
        BOOK_ID
    )[1]["result"]

    assert result["status"] == "skipped"
    assert result["failure_stage"] is None
    assert result["error_type"] is None


def test_sync_transaction_rolls_back(
    registered,
    book,
):

    completed = make_completed_page(book)

    write_checkpoint(book, [completed])

    registered.sync_checkpoint(BOOK_ID)

    before = registered.get_pages(BOOK_ID)

    before_memory = registered.get_memory(BOOK_ID)

    write_checkpoint(
        book,
        [
            completed,
            make_skipped_page(book, 2),
        ],
    )

    # Inject a failure after the page and cache
    # updates, during narrative-memory persistence.

    with registered.database.transaction() as connection:

        connection.execute(
            """
            CREATE TRIGGER fail_memory_update

            BEFORE UPDATE ON narrative_memory

            BEGIN

                SELECT RAISE(
                    ABORT,
                    'Simulated memory failure'
                );

            END
            """
        )

    import sqlite3

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Simulated memory failure",
    ):

        registered.sync_checkpoint(BOOK_ID)

    assert registered.get_pages(BOOK_ID) == before

    assert registered.get_memory(
        BOOK_ID
    ) == before_memory


# ==========================================
# Illustration cache
# ==========================================

@pytest.fixture
def cached(registered, book):

    write_checkpoint(
        book,
        [make_completed_page(book)],
    )

    registered.sync_checkpoint(BOOK_ID)

    return registered


def lookup(repository):

    return repository.get_cached_illustration(
        BOOK_ID,
        1,
        CONFIGURATION,
        INPUT_FINGERPRINT,
    )


def test_illustration_cache_hit(cached, book):

    assert lookup(cached) == (
        book.book_dir
        / "illustrations"
        / "page_001.png"
    )


def test_illustration_cache_configuration_mismatch(cached):

    assert cached.get_cached_illustration(
        BOOK_ID,
        1,
        "d" * 64,
        INPUT_FINGERPRINT,
    ) is None


def test_illustration_cache_input_mismatch(cached):

    assert cached.get_cached_illustration(
        BOOK_ID,
        1,
        CONFIGURATION,
        "d" * 64,
    ) is None


def test_missing_illustration_is_cache_miss(
    cached,
    book,
):

    path = (
        book.book_dir
        / "illustrations"
        / "page_001.png"
    )

    path.unlink()

    assert lookup(cached) is None


def test_corrupt_illustration_is_cache_miss(
    cached,
    book,
):

    path = (
        book.book_dir
        / "illustrations"
        / "page_001.png"
    )

    path.write_bytes(b"invalid image")

    assert lookup(cached) is None


def test_replaced_valid_image_is_cache_miss(
    cached,
    book,
):

    make_png(
        book.book_dir
        / "illustrations"
        / "page_001.png",
        color="red",
    )

    assert lookup(cached) is None


def test_missing_analysis_is_cache_miss(
    cached,
    book,
):

    path = (
        book.book_dir
        / "analysis"
        / "page_001.json"
    )

    path.unlink()

    assert lookup(cached) is None


def test_skipped_page_has_no_illustration_cache(
    registered,
    book,
):

    write_checkpoint(
        book,
        [make_skipped_page(book, 1)],
    )

    registered.sync_checkpoint(BOOK_ID)

    assert lookup(registered) is None


def test_unsafe_cache_path_rejected(cached):

    with cached.database.transaction() as connection:

        connection.execute(
            """
            UPDATE illustration_cache

            SET illustration_path = ?

            WHERE book_id = ?
            """,
            (
                "../../outside.png",
                BOOK_ID,
            ),
        )

    assert lookup(cached) is None


def test_corrupt_checkpoint_preserves_database(
    cached,
    book,
):

    previous = cached.get_pages(BOOK_ID)

    checkpoint = (
        book.book_dir / "checkpoint.json"
    )

    checkpoint.write_text(
        "invalid json",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):

        cached.sync_checkpoint(BOOK_ID)

    assert cached.get_pages(BOOK_ID) == previous


def test_missing_committed_asset_preserves_database(
    cached,
    book,
):

    previous = cached.get_pages(BOOK_ID)

    path = (
        book.book_dir
        / "illustrations"
        / "page_001.png"
    )

    path.unlink()

    with pytest.raises(
        ValueError,
        match="missing or corrupt",
    ):

        cached.sync_checkpoint(BOOK_ID)

    assert cached.get_pages(BOOK_ID) == previous
