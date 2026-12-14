
"""Offline integration tests for Phase 8 storage."""

import sqlite3

from io import BytesIO
from pathlib import Path

import pymupdf
import pytest

from PIL import Image

from src import page_pipeline

from src.book_repository import BookRepository
from src.pipeline import process_book
from src.pipeline_schemas import PipelineConfig

from src.schemas import (
    Character,
    MemoryUpdate,
    PageAnalysis,
    Scene,
)

from src.storage_manager import (
    get_book_id,
    load_json,
)

import shutil
import subprocess
import sys

from src.storage_manager import (
    StorageBusyError,
    storage_operation,
)


CONFIG = PipelineConfig(
    render_dpi=72,
    max_portraits=0,
)


def create_pdf(path, texts):
    """Create a small digitally generated test PDF."""

    with pymupdf.open() as document:

        for text in texts:

            page = document.new_page()

            if text is not None:

                page.insert_text(
                    (72, 72),
                    text,
                )

        document.save(path)

    return path


@pytest.fixture
def storage_root(tmp_path):

    return tmp_path / "books"


@pytest.fixture
def provider_calls(monkeypatch):
    """Replace AI providers with deterministic local functions."""

    calls = {
        "analysis": [],
        "illustration": [],
    }

    buffer = BytesIO()

    Image.new(
        "RGB",
        (64, 64),
        color="blue",
    ).save(
        buffer,
        format="PNG",
    )

    image_bytes = buffer.getvalue()

    def fake_analyze(text, context):

        calls["analysis"].append(text)

        character = Character(
            name="Ethan",
            appearance="Dark hair and a black coat",
        )

        return PageAnalysis(
            scene=Scene(
                characters=[character],
                location="Forest",
                objects=[],
                actions=["Walking"],
                atmosphere="Quiet",
                visual_focus="Ethan walking",
            ),
            memory_update=MemoryUpdate(
                summary=text,
                characters=[character],
                locations=[],
                objects=[],
            ),
            skip_reason=None,
        )

    def fake_generate(
        prompt,
        *,
        reference_images=(),
    ):

        calls["illustration"].append(prompt)

        return image_bytes

    def unexpected_portrait(*args, **kwargs):

        pytest.fail(
            "Portrait generation must be disabled "
            "in this integration test"
        )

    monkeypatch.setattr(
        "src.page_pipeline.analyze_page",
        fake_analyze,
    )

    monkeypatch.setattr(
        "src.page_pipeline.generate_image",
        fake_generate,
    )

    monkeypatch.setattr(
        "src.character_references.generate_image",
        unexpected_portrait,
    )

    return calls


# ==========================================
# Production pipeline persistence
# ==========================================

def test_pipeline_persists_complete_database_state(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        [
            "Ethan entered the forest.",
            None,
            "Ethan discovered a river.",
        ],
    )

    observations = []

    def observe_progress(event):

        if (
            event.stage == "page"
            and event.status in {
                "completed",
                "skipped",
            }
        ):

            repository = BookRepository(storage_root)

            memory = repository.get_memory(
                event.book_id
            )

            observations.append(
                (
                    event.page_number,
                    memory.through_page,
                )
            )

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
        on_progress=observe_progress,
    )

    repository = BookRepository(storage_root)

    book = repository.get_book(result.book_id)

    pages = repository.get_pages(result.book_id)

    memory = repository.get_memory(result.book_id)

    assert result.is_complete

    assert book["source_name"] == "novel.pdf"
    assert book["total_pages"] == 3
    assert book["status"] == "completed"
    assert book["checkpoint_digest"] is not None

    assert [
        page["status"]
        for page in pages
    ] == [
        "completed",
        "skipped",
        "completed",
    ]

    assert pages[0]["original_path"] == (
        "pages/page_001.png"
    )

    assert pages[0]["result"]["illustration_path"] == (
        "illustrations/page_001.png"
    )

    assert pages[1]["result"]["illustration_path"] is None

    assert memory.through_page == 3

    assert memory.characters[0].name == "Ethan"

    book_dir = storage_root / result.book_id

    checkpoint = load_json(
        book_dir / "checkpoint.json"
    )

    assert memory.model_dump(
        mode="json"
    ) == checkpoint["context"]

    work = load_json(
        book_dir / "analysis" / "page_001.json"
    )

    cached = repository.get_cached_illustration(
        result.book_id,
        1,
        book["configuration"],
        work["input_fingerprint"],
    )

    assert cached == (
        book_dir
        / "illustrations"
        / "page_001.png"
    )

    assert observations == [
        (1, 1),
        (2, 2),
        (3, 3),
    ]

    assert len(provider_calls["analysis"]) == 2
    assert len(provider_calls["illustration"]) == 2

    # Replay must not call either provider.

    replay = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    assert replay == result

    assert len(provider_calls["analysis"]) == 2
    assert len(provider_calls["illustration"]) == 2

    assert len(repository.list_books()) == 1


# ==========================================
# Incremental synchronization
# ==========================================

def test_incremental_sync_only_validates_new_illustrations(
    tmp_path,
    storage_root,
    provider_calls,
    monkeypatch,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        [
            "Ethan entered the forest.",
            "Ethan discovered a river.",
            "Ethan crossed the bridge.",
            "Ethan reached the village.",
        ],
    )

    original = BookRepository._build_cache_row

    validated_pages = []

    def track_cache_validation(
        self,
        book_id,
        configuration,
        page,
    ):

        validated_pages.append(
            page.page_number
        )

        return original(
            self,
            book_id,
            configuration,
            page,
        )

    monkeypatch.setattr(
        BookRepository,
        "_build_cache_row",
        track_cache_validation,
    )

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    assert result.is_complete

    # Each illustration is indexed only once
    # during the initial sequential run.

    assert validated_pages == [1, 2, 3, 4]


def test_incremental_sync_rejects_wrong_previous_digest(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        ["Ethan entered the forest."],
    )

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    repository = BookRepository(storage_root)

    before = repository.get_pages(
        result.book_id
    )

    with pytest.raises(
        ValueError,
        match="Previous checkpoint digest mismatch",
    ):

        repository.sync_checkpoint(
            result.book_id,
            previous_digest="f" * 64,
        )

    assert repository.get_pages(
        result.book_id
    ) == before


# ==========================================
# Failed pages and recovery
# ==========================================

def test_pipeline_failed_page_is_persisted_and_resumed(
    tmp_path,
    storage_root,
    provider_calls,
    monkeypatch,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        [
            "Ethan entered the forest.",
            "Ethan discovered a river.",
        ],
    )

    original = page_pipeline.generate_image

    attempts = []

    def fail_second_image(*args, **kwargs):

        attempts.append(1)

        if len(attempts) == 2:

            raise RuntimeError(
                "Simulated image generation failure"
            )

        return original(*args, **kwargs)

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.page_pipeline.generate_image",
            fail_second_image,
        )

        partial = process_book(
            pdf,
            storage_root,
            config=CONFIG,
        )

    repository = BookRepository(storage_root)

    assert partial.failed_pages == 1

    assert repository.get_book(
        partial.book_id
    )["status"] == "failed"

    pages = repository.get_pages(
        partial.book_id
    )

    assert [
        page["status"]
        for page in pages
    ] == [
        "completed",
        "failed",
    ]

    assert pages[1]["result"]["failure_stage"] == (
        "illustration"
    )

    assert repository.get_memory(
        partial.book_id
    ).through_page == 1

    completed = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    assert completed.is_complete

    assert repository.get_book(
        partial.book_id
    )["status"] == "completed"

    assert repository.get_memory(
        partial.book_id
    ).through_page == 2

    assert [
        page["status"]
        for page in repository.get_pages(
            partial.book_id
        )
    ] == [
        "completed",
        "completed",
    ]

    # Both analyses were already cached before resumption.

    assert len(provider_calls["analysis"]) == 2

    # Only two successful image generations in total.

    assert len(provider_calls["illustration"]) == 2


def test_sqlite_sync_failure_recovers_without_regeneration(
    tmp_path,
    storage_root,
    provider_calls,
    monkeypatch,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        [
            "Ethan entered the forest.",
            "Ethan discovered a river.",
        ],
    )

    book_id = get_book_id(pdf)

    original = BookRepository.sync_checkpoint

    events = []

    def fail_incremental_sync(
        self,
        book_id,
        *,
        previous_digest=None,
    ):

        if previous_digest is not None:

            raise sqlite3.OperationalError(
                "Simulated SQLite write failure"
            )

        return original(
            self,
            book_id,
            previous_digest=previous_digest,
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            BookRepository,
            "sync_checkpoint",
            fail_incremental_sync,
        )

        with pytest.raises(
            sqlite3.OperationalError,
            match="Simulated SQLite write failure",
        ):

            process_book(
                pdf,
                storage_root,
                config=CONFIG,
                on_progress=events.append,
            )

    repository = BookRepository(storage_root)

    # JSON advanced, but SQLite did not.

    checkpoint = load_json(
        storage_root
        / book_id
        / "checkpoint.json"
    )

    assert checkpoint["context"]["through_page"] == 1

    assert repository.get_memory(
        book_id
    ).through_page == 0

    assert len(provider_calls["analysis"]) == 1

    assert len(provider_calls["illustration"]) == 1

    assert not any(
        event.stage == "page"
        and event.status == "completed"
        for event in events
    )

    completed = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    assert completed.is_complete

    assert repository.get_memory(
        book_id
    ).through_page == 2

    # Page 1 must not be regenerated.

    assert len(provider_calls["analysis"]) == 2

    assert len(provider_calls["illustration"]) == 2


# ==========================================
# Reconstruction and asset integrity
# ==========================================

def test_pipeline_rebuilds_missing_database(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        ["Ethan entered the forest."],
    )

    first = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    repository = BookRepository(storage_root)

    repository.database.path.unlink()

    replay = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    assert replay == first

    reopened = BookRepository(storage_root)

    assert reopened.get_book(
        first.book_id
    )["status"] == "completed"

    assert reopened.get_memory(
        first.book_id
    ).through_page == 1

    assert len(provider_calls["analysis"]) == 1

    assert len(provider_calls["illustration"]) == 1


def test_pipeline_rejects_replaced_valid_illustration(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        ["Ethan entered the forest."],
    )

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    path = Path(
        result.pages[0].illustration_path
    )

    # Replace the illustration with another valid PNG.

    Image.new(
        "RGB",
        (64, 64),
        color="red",
    ).save(path)

    with pytest.raises(
        ValueError,
        match="cache integrity mismatch",
    ):

        process_book(
            pdf,
            storage_root,
            config=CONFIG,
        )

    assert len(provider_calls["analysis"]) == 1

    assert len(provider_calls["illustration"]) == 1


def test_pipeline_rejects_missing_committed_checkpoint(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        [None],
    )

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    assert result.is_complete
    assert result.skipped_pages == 1

    book_dir = storage_root / result.book_id

    (book_dir / "checkpoint.json").unlink()

    # Remove an empty portrait directory if one was
    # initialized. This isolates the database safeguard.

    reference_dir = book_dir / "character_references"

    if reference_dir.exists():

        for child in reference_dir.iterdir():

            assert child.name == "portraits.json"
            child.unlink()

        reference_dir.rmdir()

    with pytest.raises(
        ValueError,
        match="Database contains committed state",
    ):

        process_book(
            pdf,
            storage_root,
            config=CONFIG,
        )

    assert provider_calls["analysis"] == []

    assert provider_calls["illustration"] == []


# ==========================================
# Safe book deletion
# ==========================================

def test_delete_book_and_preserve_other_books(
    tmp_path,
    storage_root,
    provider_calls,
):

    first_pdf = create_pdf(
        tmp_path / "first.pdf",
        ["Ethan entered the forest."],
    )

    second_pdf = create_pdf(
        tmp_path / "second.pdf",
        ["Ethan reached the village."],
    )

    first = process_book(
        first_pdf,
        storage_root,
        config=CONFIG,
    )

    second = process_book(
        second_pdf,
        storage_root,
        config=CONFIG,
    )

    repository = BookRepository(storage_root)

    first_dir = storage_root / first.book_id
    second_dir = storage_root / second.book_id

    assert repository.delete_book(
        first.book_id
    ) is True

    assert not first_dir.exists()

    assert second_dir.is_dir()

    assert first_pdf.is_file()
    assert second_pdf.is_file()

    assert repository.database.path.is_file()

    assert repository.get_book(
        first.book_id
    ) is None

    assert repository.get_pages(
        first.book_id
    ) == []

    assert repository.get_memory(
        first.book_id
    ) is None

    # Verify physical SQL records were removed,
    # not merely hidden from catalogue queries.

    with repository.database.connection() as connection:

        for table in (
            "books",
            "pages",
            "narrative_memory",
            "illustration_cache",
        ):

            deleted_count = connection.execute(
                f"""
                SELECT COUNT(*)
                FROM {table}
                WHERE book_id = ?
                """,
                (first.book_id,),
            ).fetchone()[0]

            remaining_count = connection.execute(
                f"""
                SELECT COUNT(*)
                FROM {table}
                WHERE book_id = ?
                """,
                (second.book_id,),
            ).fetchone()[0]

            assert deleted_count == 0
            assert remaining_count == 1

    assert repository.get_pending_deletions() == []

    # Repeated deletion must be safe.

    assert repository.delete_book(
        first.book_id
    ) is False

    assert len(repository.list_books()) == 1

    # A successfully deleted book can be processed again.

    recreated = process_book(
        first_pdf,
        storage_root,
        config=CONFIG,
    )

    assert recreated.is_complete

    assert recreated.book_id == first.book_id

    assert len(repository.list_books()) == 2


def test_delete_rejects_invalid_and_unregistered_books(
    tmp_path,
    storage_root,
):

    repository = BookRepository(storage_root)

    unknown_id = "a" * 64

    unregistered = storage_root / unknown_id

    unregistered.mkdir()

    protected_file = unregistered / "keep.txt"

    protected_file.write_text(
        "Unregistered data",
        encoding="utf-8",
    )

    assert repository.delete_book(
        unknown_id
    ) is False

    for invalid_id in (
        "",
        "../outside",
        "a" * 63,
        "g" * 64,
        str(tmp_path),
    ):

        with pytest.raises(ValueError):

            repository.delete_book(
                invalid_id
            )

    assert protected_file.read_text(
        encoding="utf-8"
    ) == "Unregistered data"


# ==========================================
# Interrupted deletion recovery
# ==========================================

def test_interrupted_filesystem_deletion_can_be_retried(
    tmp_path,
    storage_root,
    provider_calls,
    monkeypatch,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        ["Ethan entered the forest."],
    )

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    repository = BookRepository(storage_root)

    book_dir = storage_root / result.book_id

    work = load_json(
        book_dir / "analysis" / "page_001.json"
    )

    configuration = repository.get_book(
        result.book_id
    )["configuration"]

    def fail_after_partial_deletion(directory):

        (directory / "checkpoint.json").unlink()

        raise OSError(
            "Simulated filesystem deletion failure"
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.book_repository.shutil.rmtree",
            fail_after_partial_deletion,
        )

        with pytest.raises(
            OSError,
            match="Simulated filesystem deletion failure",
        ):

            repository.delete_book(
                result.book_id
            )

    assert book_dir.exists()

    assert not (
        book_dir / "checkpoint.json"
    ).exists()

    assert repository.get_pending_deletions() == [
        result.book_id
    ]

    # Incompletely deleted books are hidden.

    assert repository.get_book(
        result.book_id
    ) is None

    assert repository.list_books() == []

    assert repository.get_pages(
        result.book_id
    ) == []

    assert repository.get_memory(
        result.book_id
    ) is None

    assert repository.get_cached_illustration(
        result.book_id,
        1,
        configuration,
        work["input_fingerprint"],
    ) is None

    # Processing must not recreate deleted artifacts.

    with pytest.raises(
        ValueError,
        match="Book deletion is in progress",
    ):

        process_book(
            pdf,
            storage_root,
            config=CONFIG,
        )

    assert not (
        book_dir / "checkpoint.json"
    ).exists()

    assert len(provider_calls["analysis"]) == 1
    assert len(provider_calls["illustration"]) == 1

    # Simulate application restart and retry.

    reopened = BookRepository(storage_root)

    assert reopened.delete_book(
        result.book_id
    ) is True

    assert not book_dir.exists()

    assert reopened.get_pending_deletions() == []

    assert reopened.list_books() == []


def test_database_deletion_failure_can_be_retried(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        ["Ethan entered the forest."],
    )

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    repository = BookRepository(storage_root)

    book_dir = storage_root / result.book_id

    with repository.database.transaction() as connection:

        connection.execute(
            """
            CREATE TRIGGER fail_book_deletion

            BEFORE DELETE ON books

            BEGIN

                SELECT RAISE(
                    ABORT,
                    'Simulated database deletion failure'
                );

            END
            """
        )

    with pytest.raises(
        sqlite3.IntegrityError,
        match="Simulated database deletion failure",
    ):

        repository.delete_book(
            result.book_id
        )

    # Filesystem deletion succeeded,
    # but the final SQL transaction failed.

    assert not book_dir.exists()

    assert repository.get_pending_deletions() == [
        result.book_id
    ]

    with pytest.raises(
        ValueError,
        match="Book deletion is in progress",
    ):

        process_book(
            pdf,
            storage_root,
            config=CONFIG,
        )

    assert not book_dir.exists()

    with repository.database.transaction() as connection:

        connection.execute(
            "DROP TRIGGER fail_book_deletion"
        )

    assert repository.delete_book(
        result.book_id
    ) is True

    assert repository.get_pending_deletions() == []

    with repository.database.connection() as connection:

        for table in (
            "books",
            "pages",
            "narrative_memory",
            "illustration_cache",
        ):

            assert connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 0


def test_delete_book_with_missing_directory(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        [None],
    )

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    repository = BookRepository(storage_root)

    book_dir = storage_root / result.book_id

    shutil.rmtree(book_dir)

    assert repository.delete_book(
        result.book_id
    ) is True

    assert repository.get_book(
        result.book_id
    ) is None

    assert repository.get_pending_deletions() == []


# ==========================================
# Storage operation coordination
# ==========================================

def test_storage_lock_blocks_overlapping_operations(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        ["Ethan entered the forest."],
    )

    with storage_operation(storage_root):

        with pytest.raises(StorageBusyError):

            process_book(
                pdf,
                storage_root,
                config=CONFIG,
            )

        # Verify the lock also works across processes.

        script = """
import sys

from src.storage_manager import (
    StorageBusyError,
    storage_operation,
)

try:

    with storage_operation(sys.argv[1]):
        pass

except StorageBusyError:

    print("busy")

else:

    raise SystemExit(
        "Lock was unexpectedly acquired"
    )
"""

        child = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                str(storage_root),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )

        assert child.returncode == 0, child.stderr

        assert child.stdout.strip() == "busy"

    assert provider_calls["analysis"] == []
    assert provider_calls["illustration"] == []

    # A failed operation must also release its lock.

    with pytest.raises(
        RuntimeError,
        match="Simulated failure",
    ):

        with storage_operation(storage_root):

            raise RuntimeError(
                "Simulated failure"
            )

    # Once released, normal processing can continue.

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    assert result.is_complete


def test_deletion_is_blocked_during_processing(
    tmp_path,
    storage_root,
    provider_calls,
):

    first_pdf = create_pdf(
        tmp_path / "first.pdf",
        ["Ethan entered the forest."],
    )

    second_pdf = create_pdf(
        tmp_path / "second.pdf",
        ["Ethan reached the village."],
    )

    first = process_book(
        first_pdf,
        storage_root,
        config=CONFIG,
    )

    repository = BookRepository(storage_root)

    blocked = []

    def attempt_deletion(event):

        if (
            event.stage == "book"
            and event.status == "started"
        ):

            try:

                repository.delete_book(
                    first.book_id
                )

            except StorageBusyError:

                blocked.append(True)

    second = process_book(
        second_pdf,
        storage_root,
        config=CONFIG,
        on_progress=attempt_deletion,
    )

    assert second.is_complete

    assert blocked == [True]

    assert repository.get_book(
        first.book_id
    ) is not None

    assert repository.delete_book(
        first.book_id
    ) is True

    assert repository.get_book(
        second.book_id
    ) is not None


# ==========================================
# Filesystem path safety
# ==========================================

def test_delete_rejects_linked_book_directory(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        ["Ethan entered the forest."],
    )

    result = process_book(
        pdf,
        storage_root,
        config=CONFIG,
    )

    repository = BookRepository(storage_root)

    book_dir = storage_root / result.book_id

    outside = tmp_path / "outside_storage"

    book_dir.rename(outside)

    try:

        book_dir.symlink_to(
            outside,
            target_is_directory=True,
        )

    except (OSError, NotImplementedError):

        pytest.skip(
            "Directory symlinks are unavailable "
            "in this environment"
        )

    with pytest.raises(
        ValueError,
        match="Unsafe book storage directory",
    ):

        repository.delete_book(
            result.book_id
        )

    assert outside.is_dir()

    assert (
        outside / "checkpoint.json"
    ).is_file()

    assert repository.get_pending_deletions() == []

    assert repository.get_book(
        result.book_id
    )["status"] == "completed"


def test_pipeline_rejects_linked_asset_directory(
    tmp_path,
    storage_root,
    provider_calls,
):

    pdf = create_pdf(
        tmp_path / "novel.pdf",
        ["Ethan entered the forest."],
    )

    book_id = get_book_id(pdf)

    book_dir = storage_root / book_id

    book_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    outside = tmp_path / "protected_directory"

    outside.mkdir()

    sentinel = outside / "keep.txt"

    sentinel.write_text(
        "Protected external data",
        encoding="utf-8",
    )

    linked_directory = book_dir / "pages"

    try:

        linked_directory.symlink_to(
            outside,
            target_is_directory=True,
        )

    except (OSError, NotImplementedError):

        if sys.platform != "win32":

            pytest.skip(
                "Directory symlinks unavailable"
            )

        # Windows junctions normally do not require
        # the privileges needed for symbolic links.

        junction = subprocess.run(
            [
                "cmd.exe",
                "/c",
                "mklink",
                "/J",
                str(linked_directory),
                str(outside),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )

        if junction.returncode != 0:

            pytest.skip(
                "Directory links unavailable"
            )

    with pytest.raises(
        ValueError,
        match="Unsafe linked artifact",
    ):

        process_book(
            pdf,
            storage_root,
            config=CONFIG,
        )

    assert sentinel.read_text(
        encoding="utf-8"
    ) == "Protected external data"

    assert list(outside.iterdir()) == [sentinel]

    assert not (
        book_dir / "pages.json"
    ).exists()

    assert provider_calls["analysis"] == []

    assert provider_calls["illustration"] == []