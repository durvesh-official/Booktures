
"""Offline upload and recovery tests for Booktures."""

from hashlib import sha256
from io import BytesIO

import pymupdf
import pytest

from src.book_repository import BookRepository

from src.pipeline import process_book

from src.storage_manager import (
    StorageBusyError,
    storage_operation,
)

from src.upload_manager import (
    UploadManager,
    UploadRejected,
    recover_storage,
)


def make_pdf(
    texts=("Chapter 1",),
    *,
    width=595,
    height=842,
    encrypted=False,
):

    with pymupdf.open() as document:

        for text in texts:

            page = document.new_page(
                width=width,
                height=height,
            )

            page.insert_text(
                (72, 72),
                text,
            )

        if encrypted:

            return document.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                owner_pw="owner-password",
                user_pw="user-password",
            )

        return document.tobytes()


@pytest.fixture
def repository(tmp_path):

    return BookRepository(
        tmp_path / "books"
    )


@pytest.fixture
def manager(repository):

    return UploadManager(repository)


@pytest.fixture
def pdf_bytes():

    return make_pdf()


def test_upload_persists_pdf_and_metadata(
    manager,
    repository,
    pdf_bytes,
):

    result = manager.save(
        BytesIO(pdf_bytes),
        "sample.pdf",
    )

    expected_id = sha256(
        pdf_bytes
    ).hexdigest()

    assert result.book_id == expected_id

    assert result.duplicate is False

    source = repository.get_source_path(
        expected_id
    )

    assert source.read_bytes() == pdf_bytes

    book = repository.get_book(expected_id)

    assert book["source_name"] == "sample.pdf"

    assert book["status"] == "pending"

    assert book["total_pages"] == 1

    pages = repository.get_pages(expected_id)

    assert len(pages) == 1

    assert pages[0]["status"] == "pending"

    assert pages[0]["original_path"] == (
        "pages/page_001.png"
    )

    assert not (
        source.parent / "pages"
    ).exists()

    assert not list(
        repository.storage_root.glob(
            ".upload-*.tmp"
        )
    )


def test_duplicate_upload_preserves_metadata(
    manager,
    repository,
    pdf_bytes,
):

    first = manager.save(
        BytesIO(pdf_bytes),
        "first.pdf",
    )

    second = manager.save(
        BytesIO(pdf_bytes),
        "renamed.pdf",
    )

    assert first.book_id == second.book_id

    assert second.duplicate is True

    assert len(repository.list_books()) == 1

    book = repository.get_book(
        first.book_id
    )

    assert book["source_name"] == "first.pdf"


def test_safe_filename(
    manager,
    repository,
    pdf_bytes,
):

    result = manager.save(
        BytesIO(pdf_bytes),
        r"..\..\outside\fiction.pdf",
    )

    assert result.book["source_name"] == (
        "fiction.pdf"
    )

    assert repository.get_source_path(
        result.book_id
    ).name == "source.pdf"


@pytest.mark.parametrize(
    "contents,filename,status",
    [
        (b"", "empty.pdf", 400),
        (b"not a PDF", "invalid.pdf", 400),
        (b"anything", "sample.exe", 415),
    ],
)
def test_invalid_upload_cleanup(
    manager,
    repository,
    contents,
    filename,
    status,
):

    with pytest.raises(UploadRejected) as error:

        manager.save(
            BytesIO(contents),
            filename,
        )

    assert error.value.status_code == status

    assert repository.list_books() == []

    assert not list(
        repository.storage_root.glob(
            ".upload-*.tmp"
        )
    )


def test_upload_size_limit(
    repository,
    pdf_bytes,
):

    manager = UploadManager(
        repository,
        max_bytes=10,
    )

    with pytest.raises(UploadRejected) as error:

        manager.save(
            BytesIO(pdf_bytes),
            "sample.pdf",
        )

    assert error.value.status_code == 413

    assert repository.list_books() == []


def test_page_count_limit(repository):

    manager = UploadManager(
        repository,
        max_pages=1,
    )

    contents = make_pdf(
        ("Chapter 1", "Chapter 2")
    )

    with pytest.raises(UploadRejected) as error:

        manager.save(
            BytesIO(contents),
            "large.pdf",
        )

    assert error.value.status_code == 413


def test_password_protected_pdf(manager):

    contents = make_pdf(encrypted=True)

    with pytest.raises(UploadRejected) as error:

        manager.save(
            BytesIO(contents),
            "encrypted.pdf",
        )

    assert error.value.status_code == 400


def test_excessive_render_dimensions(manager):

    contents = make_pdf(
        width=5000,
        height=5000,
    )

    with pytest.raises(UploadRejected) as error:

        manager.save(
            BytesIO(contents),
            "large-page.pdf",
        )

    assert error.value.status_code == 413


@pytest.mark.parametrize(
    "damage",
    ["missing", "corrupt"],
)
def test_reupload_repairs_managed_source(
    manager,
    repository,
    pdf_bytes,
    damage,
):

    result = manager.save(
        BytesIO(pdf_bytes),
        "sample.pdf",
    )

    source = repository.get_source_path(
        result.book_id
    )

    if damage == "missing":

        source.unlink()

    else:

        source.write_bytes(b"damaged PDF")

    repaired = manager.save(
        BytesIO(pdf_bytes),
        "another-name.pdf",
    )

    assert repaired.duplicate is True

    assert repaired.book_id == result.book_id

    assert source.read_bytes() == pdf_bytes

    assert repaired.book["source_name"] == (
        "sample.pdf"
    )


def test_interrupted_source_publication(
    manager,
    repository,
    pdf_bytes,
    monkeypatch,
):

    def fail_replace(*args, **kwargs):

        raise OSError(
            "Simulated file publication failure"
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.upload_manager.os.replace",
            fail_replace,
        )

        with pytest.raises(OSError):

            manager.save(
                BytesIO(pdf_bytes),
                "sample.pdf",
            )

    book_id = sha256(pdf_bytes).hexdigest()

    book = repository.get_book(book_id)

    assert book is not None

    assert book["status"] == "pending"

    assert not repository.get_source_path(
        book_id
    ).exists()

    assert not list(
        repository.storage_root.glob(
            ".upload-*.tmp"
        )
    )

    repaired = manager.save(
        BytesIO(pdf_bytes),
        "sample.pdf",
    )

    assert repaired.duplicate is True

    assert repository.get_source_path(
        book_id
    ).read_bytes() == pdf_bytes


def test_upload_respects_storage_lock(
    manager,
    repository,
    pdf_bytes,
):

    with storage_operation(
        repository.storage_root
    ):

        with pytest.raises(StorageBusyError):

            manager.save(
                BytesIO(pdf_bytes),
                "sample.pdf",
            )

    assert repository.list_books() == []


def test_uploaded_book_pipeline_compatibility(
    manager,
    repository,
    pdf_bytes,
):

    uploaded = manager.save(
        BytesIO(pdf_bytes),
        "original-name.pdf",
    )

    source = repository.get_source_path(
        uploaded.book_id
    )

    # The PDF contains a standalone chapter heading.
    # The production pipeline skips it without AI requests.

    result = process_book(
        source,
        repository.storage_root,
    )

    assert result.book_id == uploaded.book_id

    assert result.is_complete

    assert result.skipped_pages == 1

    assert result.completed_pages == 0

    stored = repository.get_book(
        uploaded.book_id
    )

    assert stored["status"] == "completed"

    assert stored["source_name"] == (
        "original-name.pdf"
    )

    # Provider-free completed-book replay.

    replay = process_book(
        source,
        repository.storage_root,
    )

    assert replay == result

    duplicate = manager.save(
        BytesIO(pdf_bytes),
        "renamed.pdf",
    )

    assert duplicate.duplicate is True

    assert duplicate.book["status"] == "completed"


def test_delete_removes_managed_source(
    manager,
    repository,
    pdf_bytes,
    tmp_path,
):

    external_pdf = tmp_path / "external.pdf"

    external_pdf.write_bytes(pdf_bytes)

    with external_pdf.open("rb") as stream:

        uploaded = manager.save(
            stream,
            "external.pdf",
        )

    source = repository.get_source_path(
        uploaded.book_id
    )

    assert repository.delete_book(
        uploaded.book_id
    )

    assert not source.parent.exists()

    assert repository.get_book(
        uploaded.book_id
    ) is None

    assert repository.get_pages(
        uploaded.book_id
    ) == []

    assert external_pdf.read_bytes() == pdf_bytes


def test_recover_abandoned_temporary_upload(
    repository,
):

    abandoned = (
        repository.storage_root
        / ".upload-abandoned.tmp"
    )

    abandoned.write_bytes(
        b"incomplete upload"
    )

    recover_storage(repository)

    assert not abandoned.exists()


def test_recover_pending_deletion(
    manager,
    repository,
    pdf_bytes,
):

    uploaded = manager.save(
        BytesIO(pdf_bytes),
        "sample.pdf",
    )

    source = repository.get_source_path(
        uploaded.book_id
    )

    with repository.database.transaction() as connection:

        connection.execute(
            """
            UPDATE books
            SET status = 'deleting'
            WHERE book_id = ?
            """,
            (uploaded.book_id,),
        )

    recover_storage(repository)

    assert not source.parent.exists()

    assert repository.get_pending_deletions() == []

    assert repository.list_books() == []


def test_reconcile_stale_checkpoint(
    manager,
    repository,
    pdf_bytes,
):

    uploaded = manager.save(
        BytesIO(pdf_bytes),
        "sample.pdf",
    )

    result = process_book(
        repository.get_source_path(
            uploaded.book_id
        ),
        repository.storage_root,
    )

    assert result.is_complete

    original = repository.get_book(
        uploaded.book_id
    )

    with repository.database.transaction() as connection:

        connection.execute(
            """
            UPDATE books
            SET status = 'partial',
                checkpoint_digest = ?
            WHERE book_id = ?
            """,
            ("0" * 64, uploaded.book_id),
        )

    recover_storage(repository)

    recovered = repository.get_book(
        uploaded.book_id
    )

    assert recovered["status"] == "completed"

    assert recovered["checkpoint_digest"] == (
        original["checkpoint_digest"]
    )


def test_recovery_rejects_missing_checkpoint(
    manager,
    repository,
    pdf_bytes,
):

    uploaded = manager.save(
        BytesIO(pdf_bytes),
        "sample.pdf",
    )

    source = repository.get_source_path(
        uploaded.book_id
    )

    result = process_book(
        source,
        repository.storage_root,
    )

    assert result.is_complete

    (
        source.parent / "checkpoint.json"
    ).unlink()

    with pytest.raises(
        ValueError,
        match="Committed book checkpoint is missing",
    ):

        recover_storage(repository)


def test_unregistered_artifacts_are_preserved(
    manager,
    repository,
    pdf_bytes,
):

    book_id = sha256(pdf_bytes).hexdigest()

    directory = (
        repository.storage_root / book_id
    )

    directory.mkdir()

    checkpoint = directory / "checkpoint.json"

    checkpoint.write_text(
        "existing artifact",
        encoding="utf-8",
    )

    with pytest.raises(UploadRejected) as error:

        manager.save(
            BytesIO(pdf_bytes),
            "sample.pdf",
        )

    assert error.value.status_code == 409

    assert checkpoint.read_text(
        encoding="utf-8"
    ) == "existing artifact"

    assert repository.list_books() == []
