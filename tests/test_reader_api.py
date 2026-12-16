"""Offline tests for the Booktures reader API."""

from io import BytesIO
from threading import Event
from time import monotonic, sleep

import pymupdf
import pytest

from fastapi.testclient import TestClient
from PIL import Image

from src.api import create_app
from src.book_repository import BookRepository

from src.schemas import (
    MemoryUpdate,
    PageAnalysis,
    Scene,
)


@pytest.fixture
def storage_root(tmp_path):

    return tmp_path / "books"


@pytest.fixture
def client(storage_root):

    with TestClient(
        create_app(storage_root)
    ) as test_client:

        yield test_client


def upload_pdf(client, texts):

    with pymupdf.open() as document:

        for text in texts:

            page = document.new_page()

            page.insert_text(
                (72, 72),
                text,
            )

        contents = document.tobytes()

    response = client.post(
        "/books/upload",
        files={
            "file": (
                "reader_test.pdf",
                contents,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201

    return response.json()["book_id"]


def wait_for_job(client, job_id):

    deadline = monotonic() + 30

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

        sleep(0.05)

    pytest.fail("Generation job timed out")


def generate_book(client, book_id):

    response = client.post(
        f"/books/{book_id}/generate"
    )

    assert response.status_code == 202

    job = wait_for_job(
        client,
        response.json()["job_id"],
    )

    assert job["status"] == "completed", job

    return job


@pytest.fixture
def mock_providers(monkeypatch):

    buffer = BytesIO()

    Image.new(
        "RGB",
        (64, 64),
        color="blue",
    ).save(
        buffer,
        format="PNG",
    )

    png_bytes = buffer.getvalue()

    def fake_analyze(text, context):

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

    def fake_generate(
        prompt,
        *,
        reference_images=(),
    ):

        return png_bytes

    monkeypatch.setattr(
        "src.page_pipeline.analyze_page",
        fake_analyze,
    )

    monkeypatch.setattr(
        "src.page_pipeline.generate_image",
        fake_generate,
    )

    return fake_analyze


# ==========================================
# Pending pages and validation
# ==========================================


def test_pending_pages(client):

    book_id = upload_pdf(
        client,
        ["Chapter 1", "Chapter 2"],
    )

    book = client.get(
        f"/books/{book_id}"
    ).json()

    assert book["total_pages"] == 2
    assert book["pending_pages"] == 2
    assert book["processed_pages"] == 0
    assert book["progress"] == 0.0
    assert book["is_complete"] is False
    assert book["can_resume"] is True

    response = client.get(
        f"/books/{book_id}/pages"
    )

    assert response.status_code == 200

    pages = response.json()

    assert len(pages) == 2

    assert [
        page["page_number"]
        for page in pages
    ] == [1, 2]

    for page in pages:

        assert page["status"] == "pending"
        assert page["original_url"] is None
        assert page["illustration_url"] is None


def test_pending_image_unavailable(client):

    book_id = upload_pdf(
        client,
        ["Chapter 1"],
    )

    response = client.get(
        f"/books/{book_id}/pages/1/original"
    )

    assert response.status_code == 404

    response = client.get(
        f"/books/{book_id}/pages/1/illustration"
    )

    assert response.status_code == 404


def test_reader_request_validation(client):

    book_id = upload_pdf(
        client,
        ["Chapter 1"],
    )

    assert client.get(
        f"/books/{book_id}/pages/0"
    ).status_code == 422

    assert client.get(
        f"/books/{book_id}/pages/abc"
    ).status_code == 422

    assert client.get(
        f"/books/{book_id}/pages/2"
    ).status_code == 404

    assert client.get(
        "/books/invalid/pages"
    ).status_code == 422

    unknown_id = "0" * 64

    assert client.get(
        f"/books/{unknown_id}/pages"
    ).status_code == 404

    assert client.get(
        f"/books/{book_id}/pages/9223372036854775808"
    ).status_code == 422

# ==========================================
# Successful reader operations
# ==========================================


def test_skipped_pages_remain_readable(client):

    book_id = upload_pdf(
        client,
        ["Chapter 1", "Chapter 2"],
    )

    generate_book(client, book_id)

    book = client.get(
        f"/books/{book_id}"
    ).json()

    assert book["completed_pages"] == 0
    assert book["skipped_pages"] == 2
    assert book["processed_pages"] == 2
    assert book["pending_pages"] == 0
    assert book["failed_pages"] == 0

    assert book["progress"] == 1.0
    assert book["is_complete"] is True
    assert book["can_resume"] is False

    response = client.get(
        f"/books/{book_id}/pages/1"
    )

    assert response.status_code == 200

    page = response.json()

    assert page["status"] == "skipped"
    assert page["original_url"] is not None
    assert page["illustration_url"] is None

    original = client.get(
        page["original_url"]
    )

    assert original.status_code == 200

    assert (
        original.headers["content-type"]
        == "image/png"
    )

    with Image.open(
        BytesIO(original.content)
    ) as image:

        image.verify()

    assert client.get(
        f"/books/{book_id}/pages/1/illustration"
    ).status_code == 404


def test_completed_illustration(
    client,
    mock_providers,
):

    book_id = upload_pdf(
        client,
        [
            "Rain fell quietly across the forest.",
            "Chapter 2",
        ],
    )

    generate_book(client, book_id)

    book = client.get(
        f"/books/{book_id}"
    ).json()

    assert book["completed_pages"] == 1
    assert book["skipped_pages"] == 1
    assert book["progress"] == 1.0

    page = client.get(
        f"/books/{book_id}/pages/1"
    ).json()

    assert page["status"] == "completed"

    assert page["original_url"] is not None
    assert page["illustration_url"] is not None

    response = client.get(
        page["illustration_url"]
    )

    assert response.status_code == 200

    assert (
        response.headers["content-type"]
        == "image/png"
    )

    with Image.open(
        BytesIO(response.content)
    ) as image:

        assert image.size == (64, 64)
        image.verify()


# ==========================================
# Image integrity and path safety
# ==========================================


def test_corrupt_original_rejected(
    client,
    storage_root,
):

    book_id = upload_pdf(
        client,
        ["Chapter 1"],
    )

    generate_book(client, book_id)

    path = (
        storage_root
        / book_id
        / "pages"
        / "page_001.png"
    )

    path.write_bytes(b"invalid PNG")

    response = client.get(
        f"/books/{book_id}/pages/1/original"
    )

    assert response.status_code == 404


def test_modified_illustration_rejected(
    client,
    storage_root,
    mock_providers,
):

    book_id = upload_pdf(
        client,
        ["Rain fell quietly across the forest."],
    )

    generate_book(client, book_id)

    path = (
        storage_root
        / book_id
        / "illustrations"
        / "page_001.png"
    )

    # Valid PNG, but its digest no longer matches.
    Image.new(
        "RGB",
        (64, 64),
        color="red",
    ).save(path)

    response = client.get(
        f"/books/{book_id}/pages/1/illustration"
    )

    assert response.status_code == 404


def test_unsafe_asset_path_rejected(
    client,
    storage_root,
):

    book_id = upload_pdf(
        client,
        ["Chapter 1"],
    )

    generate_book(client, book_id)

    outside_path = (
        storage_root / "outside.png"
    )

    Image.new(
        "RGB",
        (32, 32),
    ).save(outside_path)

    repository = BookRepository(
        storage_root
    )

    with repository.database.transaction() as connection:

        connection.execute(
            """
            UPDATE pages

            SET original_path = '../outside.png'

            WHERE book_id = ?
            AND page_number = 1
            """,
            (book_id,),
        )

    page = client.get(
        f"/books/{book_id}/pages/1"
    ).json()

    assert page["original_url"] is None

    assert client.get(
        f"/books/{book_id}/pages/1/original"
    ).status_code == 404


# ==========================================
# Concurrent reading and deletion
# ==========================================


def test_reader_access_during_generation(
    client,
    monkeypatch,
    mock_providers,
):

    entered = Event()
    release = Event()

    def blocked_analysis(text, context):

        entered.set()

        if not release.wait(timeout=15):

            raise RuntimeError(
                "Test generation timed out"
            )

        return mock_providers(text, context)

    monkeypatch.setattr(
        "src.page_pipeline.analyze_page",
        blocked_analysis,
    )

    book_id = upload_pdf(
        client,
        [
            "Chapter 1",
            "Rain fell quietly across the forest.",
        ],
    )

    response = client.post(
        f"/books/{book_id}/generate"
    )

    assert response.status_code == 202

    job_id = response.json()["job_id"]

    try:

        assert entered.wait(timeout=10)

        response = client.get(
            f"/books/{book_id}/pages"
        )

        assert response.status_code == 200

        pages = response.json()

        assert pages[0]["status"] == "skipped"

        assert pages[0]["original_url"] is not None

        original = client.get(
            pages[0]["original_url"]
        )

        assert original.status_code == 200

        book = client.get(
            f"/books/{book_id}"
        ).json()

        assert book["processed_pages"] == 1
        assert book["progress"] == 0.5

    finally:

        release.set()

    job = wait_for_job(
        client,
        job_id,
    )

    assert job["status"] == "completed"


def test_deleted_book_reader_unavailable(client):

    book_id = upload_pdf(
        client,
        ["Chapter 1"],
    )

    generate_book(client, book_id)

    response = client.delete(
        f"/books/{book_id}"
    )

    assert response.status_code == 204

    assert client.get(
        f"/books/{book_id}/pages"
    ).status_code == 404

    assert client.get(
        f"/books/{book_id}/pages/1/original"
    ).status_code == 404