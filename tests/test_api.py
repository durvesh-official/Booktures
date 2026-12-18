
"""Offline API integration tests for Booktures."""

import pytest

from fastapi.testclient import TestClient

from src.api import create_app

from src.book_repository import BookRepository

from src.page_preparation import (
    PreparedBook,
    PreparedPage,
)

import pymupdf

from hashlib import sha256

from src.storage_manager import storage_operation

from io import BytesIO
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

from PIL import Image

from src import pipeline

from src.schemas import (
    MemoryUpdate,
    PageAnalysis,
    Scene,
)

BOOK_ID = "a" * 64
CONFIGURATION = "b" * 64


@pytest.fixture
def storage_root(tmp_path):

    return tmp_path / "books"


@pytest.fixture
def client(storage_root):

    app = create_app(storage_root)

    with TestClient(app) as test_client:

        yield test_client


@pytest.fixture
def registered_book(storage_root):

    repository = BookRepository(storage_root)

    book_dir = storage_root / BOOK_ID

    book_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    book = PreparedBook(
        book_id=BOOK_ID,
        book_dir=book_dir,
        pages=(
            PreparedPage(
                page_number=1,
                text="A fictional test page.",
                original_page_path=str(
                    book_dir
                    / "pages"
                    / "page_001.png"
                ),
            ),
        ),
    )

    repository.register_book(
        book,
        "sample.pdf",
        CONFIGURATION,
    )

    return book


def test_health(client):

    response = client.get("/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok"
    }


def test_empty_book_catalogue(client):

    response = client.get("/books")

    assert response.status_code == 200

    assert response.json() == []


def test_list_registered_books(
    client,
    registered_book,
):

    response = client.get("/books")

    assert response.status_code == 200

    books = response.json()

    assert len(books) == 1

    assert books[0]["book_id"] == BOOK_ID

    assert books[0]["source_name"] == "sample.pdf"

    assert books[0]["total_pages"] == 1

    assert books[0]["status"] == "pending"


def test_get_registered_book(
    client,
    registered_book,
):

    response = client.get(
        f"/books/{BOOK_ID}"
    )

    assert response.status_code == 200

    book = response.json()

    assert book["book_id"] == BOOK_ID

    assert book["source_name"] == "sample.pdf"

    assert book["status"] == "pending"


def test_internal_metadata_not_exposed(
    client,
    registered_book,
):

    response = client.get(
        f"/books/{BOOK_ID}"
    )

    assert response.status_code == 200

    book = response.json()

    assert "configuration" not in book

    assert "checkpoint_digest" not in book

    assert "original_path" not in book


def test_unknown_book(client):

    response = client.get(
        f"/books/{BOOK_ID}"
    )

    assert response.status_code == 404

    assert response.json() == {
        "detail": "Book not found"
    }


@pytest.mark.parametrize(
    "invalid_id",
    [
        "invalid",
        "a" * 63,
        "A" * 64,
        "g" * 64,
    ],
)
def test_invalid_book_id(
    client,
    invalid_id,
):

    response = client.get(
        f"/books/{invalid_id}"
    )

    assert response.status_code == 422

    assert response.json() == {
        "detail": "Invalid request parameters"
    }


def test_application_creates_database(
    client,
    storage_root,
):

    assert (
        storage_root / "booktures.db"
    ).is_file()


def test_openapi_documentation(client):

    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "/health" in paths

    assert "/books" in paths

    assert "/books/{book_id}" in paths


def test_sanitized_internal_error(
    storage_root,
    monkeypatch,
):

    def fail(*args, **kwargs):

        raise RuntimeError(
            "Sensitive internal storage path"
        )

    app = create_app(storage_root)

    with TestClient(
        app,
        raise_server_exceptions=False,
    ) as client:

        monkeypatch.setattr(
            BookRepository,
            "list_books",
            fail,
        )

        response = client.get("/books")

    assert response.status_code == 500

    assert response.json() == {
        "detail": "Internal server error"
    }

    assert (
        "Sensitive internal storage path"
        not in response.text
    )


@pytest.fixture
def pdf_bytes():

    with pymupdf.open() as document:

        page = document.new_page()

        page.insert_text(
            (72, 72),
            "Chapter 1",
        )

        return document.tobytes()


def post_pdf(
    client,
    contents,
    filename="sample.pdf",
):

    return client.post(
        "/books/upload",
        files={
            "file": (
                filename,
                contents,
                "application/pdf",
            ),
        },
    )


def test_upload_book(
    client,
    storage_root,
    pdf_bytes,
):

    response = post_pdf(
        client,
        pdf_bytes,
    )

    assert response.status_code == 201

    book = response.json()

    expected_id = sha256(
        pdf_bytes
    ).hexdigest()

    assert book["book_id"] == expected_id

    assert book["source_name"] == "sample.pdf"

    assert book["status"] == "pending"

    assert book["total_pages"] == 1

    assert book["source_available"] is True

    assert book["duplicate"] is False

    assert "configuration" not in book

    assert "checkpoint_digest" not in book

    source = (
        storage_root
        / expected_id
        / "source.pdf"
    )

    assert source.read_bytes() == pdf_bytes

    details = client.get(
        f"/books/{expected_id}"
    )

    assert details.status_code == 200

    assert details.json()["source_available"] is True

    catalogue = client.get("/books").json()

    assert len(catalogue) == 1

    assert catalogue[0]["book_id"] == expected_id


def test_duplicate_book_upload(
    client,
    pdf_bytes,
):

    first = post_pdf(
        client,
        pdf_bytes,
        "first.pdf",
    )

    second = post_pdf(
        client,
        pdf_bytes,
        "second.pdf",
    )

    assert first.status_code == 201

    assert second.status_code == 200

    assert second.json()["duplicate"] is True

    assert second.json()["book_id"] == (
        first.json()["book_id"]
    )

    assert second.json()["source_name"] == (
        "first.pdf"
    )

    assert len(
        client.get("/books").json()
    ) == 1


@pytest.mark.parametrize(
    "contents,filename,status",
    [
        (b"", "empty.pdf", 400),
        (b"not a PDF", "invalid.pdf", 400),
        (b"text", "file.txt", 415),
    ],
)
def test_rejected_upload(
    client,
    contents,
    filename,
    status,
):

    response = post_pdf(
        client,
        contents,
        filename,
    )

    assert response.status_code == status

    assert "detail" in response.json()

    assert client.get("/books").json() == []


def test_upload_requires_file(client):

    response = client.post(
        "/books/upload"
    )

    assert response.status_code == 422


def test_oversized_upload(
    storage_root,
    pdf_bytes,
):

    app = create_app(
        storage_root,
        max_upload_bytes=10,
    )

    with TestClient(app) as client:

        response = post_pdf(
            client,
            pdf_bytes,
        )

        assert response.status_code == 413

        assert client.get("/books").json() == []


def test_upload_request_size_limit(storage_root):

    app = create_app(
        storage_root,
        max_upload_bytes=10,
    )

    with TestClient(app) as client:

        response = post_pdf(
            client,
            b"x" * (2 * 1024 * 1024),
        )

        assert response.status_code == 413

        assert response.json() == {
            "detail": "Upload request is too large"
        }


def test_uploaded_pdf_survives_restart(
    storage_root,
    pdf_bytes,
):

    with TestClient(
        create_app(storage_root)
    ) as client:

        uploaded = post_pdf(
            client,
            pdf_bytes,
        ).json()

    with TestClient(
        create_app(storage_root)
    ) as client:

        response = client.get(
            f"/books/{uploaded['book_id']}"
        )

        assert response.status_code == 200

        assert response.json()["source_available"] is True

        assert response.json()["status"] == "pending"


def test_delete_uploaded_book(
    client,
    storage_root,
    pdf_bytes,
):

    uploaded = post_pdf(
        client,
        pdf_bytes,
    ).json()

    book_id = uploaded["book_id"]

    response = client.delete(
        f"/books/{book_id}"
    )

    assert response.status_code == 204

    assert response.content == b""

    assert not (
        storage_root / book_id
    ).exists()

    assert client.get(
        f"/books/{book_id}"
    ).status_code == 404

    assert client.get("/books").json() == []


def test_delete_unknown_book(client):

    response = client.delete(
        "/books/" + "a" * 64
    )

    assert response.status_code == 404


def test_delete_invalid_book_id(client):

    response = client.delete(
        "/books/invalid"
    )

    assert response.status_code == 422


def test_upload_and_delete_storage_conflict(
    client,
    storage_root,
    pdf_bytes,
):

    uploaded = post_pdf(
        client,
        pdf_bytes,
    ).json()

    with storage_operation(storage_root):

        upload_response = post_pdf(
            client,
            pdf_bytes,
        )

        delete_response = client.delete(
            f"/books/{uploaded['book_id']}"
        )

    assert upload_response.status_code == 409

    assert delete_response.status_code == 409

    assert client.get(
        f"/books/{uploaded['book_id']}"
    ).status_code == 200


def test_existing_book_without_managed_source(
    client,
    registered_book,
):

    response = client.get(
        f"/books/{BOOK_ID}"
    )

    assert response.status_code == 200

    assert response.json()["source_available"] is False


def test_startup_recovers_temporary_upload(
    storage_root,
):

    storage_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    abandoned = (
        storage_root / ".upload-abandoned.tmp"
    )

    abandoned.write_bytes(
        b"incomplete upload"
    )

    with TestClient(
        create_app(storage_root)
    ) as client:

        assert client.get(
            "/health"
        ).status_code == 200

        assert not abandoned.exists()


def make_generation_pdf(texts):

    with pymupdf.open() as document:

        for text in texts:

            page = document.new_page()

            page.insert_text(
                (72, 72),
                text,
            )

        return document.tobytes()


def wait_for_api_job(
    client,
    job_id,
    timeout=15,
):

    deadline = monotonic() + timeout

    while monotonic() < deadline:

        response = client.get(
            f"/jobs/{job_id}"
        )

        assert response.status_code == 200

        job = response.json()

        if job["status"] in {
            "completed",
            "failed",
        }:

            return job

        sleep(0.02)

    pytest.fail(
        "API generation job did not finish"
    )


def test_generate_unknown_book(client):

    response = client.post(
        "/books/" + "a" * 64 + "/generate"
    )

    assert response.status_code == 404


def test_generate_without_source(
    client,
    registered_book,
):

    response = client.post(
        f"/books/{BOOK_ID}/generate"
    )

    assert response.status_code == 409

    assert "Source PDF" in (
        response.json()["detail"]
    )


def test_generate_invalid_book_id(client):

    response = client.post(
        "/books/invalid/generate"
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "job_id,status",
    [
        ("invalid", 422),
        (str(uuid4()), 404),
    ],
)
def test_invalid_or_unknown_job(
    client,
    job_id,
    status,
):

    response = client.get(
        f"/jobs/{job_id}"
    )

    assert response.status_code == status


def test_api_generation_progress_and_conflicts(
    client,
    pdf_bytes,
    monkeypatch,
):

    contents = make_generation_pdf(
        ["Chapter 1", "Chapter 2"]
    )

    first = post_pdf(
        client,
        contents,
        "first.pdf",
    ).json()

    second = post_pdf(
        client,
        pdf_bytes,
        "second.pdf",
    ).json()

    ready = Event()

    release = Event()

    original_process_page = (
        pipeline.process_page
    )

    def controlled_process_page(
        page,
        *args,
        **kwargs,
    ):

        if page.page_number == 2:

            ready.set()

            if not release.wait(timeout=10):

                raise RuntimeError(
                    "Test worker was not released"
                )

        return original_process_page(
            page,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        pipeline,
        "process_page",
        controlled_process_page,
    )

    response = client.post(
        f"/books/{first['book_id']}/generate"
    )

    assert response.status_code == 202

    job_id = response.json()["job_id"]

    try:

        assert ready.wait(timeout=10)

        job = client.get(
            f"/jobs/{job_id}"
        ).json()

        assert job["status"] == "running"

        assert job["current_page"] == 2

        assert job["processed_pages"] == 1

        assert job["progress"] == 0.5

        # Ordinary API requests remain responsive.

        assert client.get(
            "/health"
        ).status_code == 200

        book = client.get(
            f"/books/{first['book_id']}"
        ).json()

        assert book["active_job_id"] == job_id

        assert book["status"] == "partial"

        # Duplicate requests reuse the active job.

        duplicate = client.post(
            f"/books/{first['book_id']}/generate"
        )

        assert duplicate.status_code == 202

        assert duplicate.json()["job_id"] == (
            job_id
        )

        # Another book cannot generate concurrently.

        competing = client.post(
            f"/books/{second['book_id']}/generate"
        )

        assert competing.status_code == 409

        # Upload and deletion are blocked during
        # active generation.

        assert post_pdf(
            client,
            pdf_bytes,
        ).status_code == 409

        assert client.delete(
            f"/books/{first['book_id']}"
        ).status_code == 409

        assert client.delete(
            f"/books/{second['book_id']}"
        ).status_code == 409

    finally:

        release.set()

    finished = wait_for_api_job(
        client,
        job_id,
    )

    assert finished["status"] == "completed"

    assert finished["processed_pages"] == 2

    assert finished["progress"] == 1.0

    book = client.get(
        f"/books/{first['book_id']}"
    ).json()

    assert book["status"] == "completed"

    assert book["active_job_id"] is None


def test_api_generation_failure_and_resume(
    client,
    monkeypatch,
):

    contents = make_generation_pdf(
        ["Chapter 1", "Chapter 2"]
    )

    uploaded = post_pdf(
        client,
        contents,
    ).json()

    book_id = uploaded["book_id"]

    original_process_page = (
        pipeline.process_page
    )

    calls = []

    def fail_second_page_once(
        page,
        *args,
        **kwargs,
    ):

        calls.append(
            page.page_number
        )

        if calls == [1, 2]:

            raise RuntimeError(
                "Simulated sensitive provider failure"
            )

        return original_process_page(
            page,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        pipeline,
        "process_page",
        fail_second_page_once,
    )

    first = client.post(
        f"/books/{book_id}/generate"
    )

    assert first.status_code == 202

    failed = wait_for_api_job(
        client,
        first.json()["job_id"],
    )

    assert failed["status"] == "failed"

    assert failed["processed_pages"] == 1

    assert failed["progress"] == 0.5

    assert failed["error"] is not None

    assert (
        "Simulated sensitive provider failure"
        not in failed["error"]
    )

    book = client.get(
        f"/books/{book_id}"
    ).json()

    assert book["status"] == "failed"

    assert book["active_job_id"] is None

    # The same endpoint resumes the failed book.

    second = client.post(
        f"/books/{book_id}/generate"
    )

    assert second.status_code == 202

    assert second.json()["job_id"] != (
        first.json()["job_id"]
    )

    completed = wait_for_api_job(
        client,
        second.json()["job_id"],
    )

    assert completed["status"] == "completed"

    assert completed["processed_pages"] == 2

    assert completed["progress"] == 1.0

    # The previously committed first page was
    # not processed again.

    assert calls == [1, 2, 2]

    assert client.get(
        f"/books/{book_id}"
    ).json()["status"] == "completed"


def test_illustrated_generation_and_restart_replay(
    storage_root,
    monkeypatch,
):

    calls = {
        "analysis": 0,
        "illustration": 0,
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

        calls["analysis"] += 1

        return PageAnalysis(
            scene=Scene(
                characters=[],
                location="Forest",
                objects=[],
                actions=[
                    "Mist drifts over a forest path"
                ],
                atmosphere="Quiet",
                visual_focus="A misty forest path",
            ),
            memory_update=MemoryUpdate(
                summary=text,
                characters=[],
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

        calls["illustration"] += 1

        return image_bytes

    monkeypatch.setattr(
        "src.page_pipeline.analyze_page",
        fake_analyze,
    )

    monkeypatch.setattr(
        "src.page_pipeline.generate_image",
        fake_generate,
    )

    contents = make_generation_pdf(
        [
            "Chapter 1",
            "Mist drifted across the quiet forest path.",
        ]
    )

    with TestClient(
        create_app(storage_root)
    ) as client:

        uploaded = post_pdf(
            client,
            contents,
        ).json()

        book_id = uploaded["book_id"]

        response = client.post(
            f"/books/{book_id}/generate"
        )

        assert response.status_code == 202

        old_job_id = response.json()[
            "job_id"
        ]

        completed = wait_for_api_job(
            client,
            old_job_id,
        )

        assert completed["status"] == "completed"

        assert completed["processed_pages"] == 2

        assert completed["progress"] == 1.0

        assert calls == {
            "analysis": 1,
            "illustration": 1,
        }

        repository = BookRepository(
            storage_root
        )

        pages = repository.get_pages(
            book_id
        )

        assert [
            page["status"]
            for page in pages
        ] == [
            "skipped",
            "completed",
        ]

        illustration = (
            storage_root
            / book_id
            / "illustrations"
            / "page_002.png"
        )

        assert illustration.is_file()

        assert client.get(
            f"/books/{book_id}"
        ).json()["status"] == "completed"

    # Restart the API against the same persistent storage.

    with TestClient(
        create_app(storage_root)
    ) as client:

        # Temporary in-memory job IDs do not survive.

        assert client.get(
            f"/jobs/{old_job_id}"
        ).status_code == 404

        book = client.get(
            f"/books/{book_id}"
        ).json()

        assert book["status"] == "completed"

        assert book["source_available"] is True

        response = client.post(
            f"/books/{book_id}/generate"
        )

        assert response.status_code == 202

        replay = wait_for_api_job(
            client,
            response.json()["job_id"],
        )

        assert replay["status"] == "completed"

        assert replay["progress"] == 1.0

        # No additional provider operations were needed.

        assert calls == {
            "analysis": 1,
            "illustration": 1,
        }

def test_upload_actual_request_bytes_are_bounded(storage_root):
    app = create_app(storage_root, max_upload_bytes=10)
    boundary = "booktures-test-boundary"
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}

    def upload_chunks():
        yield (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="large.pdf"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
        ).encode()
        for _ in range(3):
            yield b"x" * (512 * 1024)
        yield f"\r\n--{boundary}--\r\n".encode()

    with TestClient(app) as client:
        response = client.post("/books/upload", headers=headers, content=upload_chunks())
        assert response.status_code == 413
        assert client.get("/books").json() == []


def test_upload_rejects_extra_file_parts(storage_root, pdf_bytes):
    with TestClient(create_app(storage_root)) as client:
        response = client.post(
            "/books/upload",
            files=[
                ("file", ("one.pdf", pdf_bytes, "application/pdf")),
                ("file", ("two.pdf", pdf_bytes, "application/pdf")),
            ],
        )
        assert response.status_code == 400
        assert client.get("/books").json() == []
