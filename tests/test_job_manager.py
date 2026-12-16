
"""Offline tests for background generation coordination."""

from io import BytesIO
from threading import Event
from time import monotonic, sleep

import pymupdf
import pytest

from src.book_repository import BookRepository

from src.job_manager import (
    JobManager,
    JobRejected,
)

from src.pipeline_schemas import (
    BookResult,
    PageResult,
    PipelineConfig,
)

from src.progress import ProgressEvent

from src.upload_manager import UploadManager


@pytest.fixture
def repository(tmp_path):

    return BookRepository(
        tmp_path / "books"
    )


@pytest.fixture
def uploaded(repository):

    with pymupdf.open() as document:

        for number in range(1, 3):

            page = document.new_page()

            page.insert_text(
                (72, 72),
                f"Chapter {number}",
            )

        contents = document.tobytes()

    return UploadManager(repository).save(
        BytesIO(contents),
        "test.pdf",
    )


@pytest.fixture
def manager(repository):

    manager = JobManager(repository)

    try:

        yield manager

    finally:

        manager.shutdown()


def wait_for_job(
    manager,
    job_id,
    timeout=10,
):

    deadline = monotonic() + timeout

    while monotonic() < deadline:

        job = manager.get(job_id)

        assert job is not None

        if job.status in {
            "completed",
            "failed",
        }:

            return job

        sleep(0.01)

    pytest.fail(
        "Generation job did not finish"
    )


def test_job_progress_and_concurrency(
    manager,
    uploaded,
    monkeypatch,
):

    ready = Event()

    release = Event()

    def fake_process_book(
        pdf_path,
        storage_root,
        *,
        config,
        resume,
        on_progress,
    ):

        assert resume is True

        on_progress(
            ProgressEvent(
                stage="analysis",
                status="failed",
                book_id=uploaded.book_id,
                page_number=2,
                total_pages=2,
                processed_pages=1,
                elapsed_seconds=0.1,
            )
        )

        ready.set()

        if not release.wait(timeout=10):

            raise RuntimeError(
                "Test worker was not released"
            )

        return BookResult(
            book_id=uploaded.book_id,
            total_pages=2,
            pages=[
                PageResult(
                    page_number=number,
                    status="skipped",
                    original_page_path=(
                        f"page_{number:03d}.png"
                    ),
                    message="Text-only page",
                )
                for number in range(1, 3)
            ],
        )

    monkeypatch.setattr(
        "src.job_manager.process_book",
        fake_process_book,
    )

    initial = manager.start(
        uploaded.book_id
    )

    try:

        assert ready.wait(timeout=10)

        current = manager.get(
            initial.job_id
        )

        assert current.status == "running"

        assert current.processed_pages == 1

        assert current.current_page == 2

        assert current.progress == 0.5

        assert current.error is None

        duplicate = manager.start(
            uploaded.book_id
        )

        assert duplicate.job_id == (
            initial.job_id
        )

        assert manager.get_active_job_id(
            uploaded.book_id
        ) == initial.job_id

        with pytest.raises(JobRejected) as error:

            manager.start("a" * 64)

        assert error.value.status_code == 409

        with pytest.raises(JobRejected) as error:

            with manager.mutation():

                pytest.fail(
                    "Mutation must not be allowed"
                )

        assert error.value.status_code == 409

    finally:

        release.set()

    finished = wait_for_job(
        manager,
        initial.job_id,
    )

    assert finished.status == "completed"

    assert finished.processed_pages == 2

    assert finished.progress == 1.0

    assert finished.error is None

    assert finished.finished_at is not None

    assert initial.status == "queued"

    assert manager.get_active_job_id(
        uploaded.book_id
    ) is None


def test_sanitized_worker_failure(
    manager,
    uploaded,
    monkeypatch,
):

    def fail(*args, **kwargs):

        raise RuntimeError(
            "Sensitive provider credentials"
        )

    monkeypatch.setattr(
        "src.job_manager.process_book",
        fail,
    )

    job = manager.start(
        uploaded.book_id
    )

    finished = wait_for_job(
        manager,
        job.job_id,
    )

    assert finished.status == "failed"

    assert finished.error is not None

    assert (
        "Sensitive provider credentials"
        not in finished.model_dump_json()
    )

    assert manager.get_active_job_id(
        uploaded.book_id
    ) is None


def test_corrupt_source_prevents_generation(
    manager,
    repository,
    uploaded,
    monkeypatch,
):

    source = repository.get_source_path(
        uploaded.book_id
    )

    source.write_bytes(
        b"damaged PDF"
    )

    calls = []

    def unexpected_processing(*args, **kwargs):

        calls.append(True)

        raise RuntimeError(
            "Pipeline must not be called"
        )

    monkeypatch.setattr(
        "src.job_manager.process_book",
        unexpected_processing,
    )

    job = manager.start(
        uploaded.book_id
    )

    finished = wait_for_job(
        manager,
        job.job_id,
    )

    assert finished.status == "failed"

    assert "damaged" in finished.error

    assert calls == []


def test_incompatible_configuration(
    repository,
    uploaded,
):

    manager = JobManager(
        repository,
        config=PipelineConfig(
            render_dpi=72,
        ),
    )

    try:

        with pytest.raises(JobRejected) as error:

            manager.start(
                uploaded.book_id
            )

        assert error.value.status_code == 409

        assert "configuration" in (
            error.value.detail
        )

    finally:

        manager.shutdown()


def test_shutdown_rejects_new_jobs(
    manager,
    uploaded,
):

    manager.shutdown()

    with pytest.raises(JobRejected) as error:

        manager.start(
            uploaded.book_id
        )

    assert error.value.status_code == 503


def test_job_history_is_bounded(
    manager,
    uploaded,
    monkeypatch,
):

    monkeypatch.setattr(
        "src.job_manager.MAX_JOB_HISTORY",
        2,
    )

    def fake_process_book(*args, **kwargs):

        return BookResult(
            book_id=uploaded.book_id,
            total_pages=2,
            pages=[
                PageResult(
                    page_number=number,
                    status="skipped",
                    original_page_path=(
                        f"page_{number:03d}.png"
                    ),
                    message="Text-only page",
                )
                for number in range(1, 3)
            ],
        )

    monkeypatch.setattr(
        "src.job_manager.process_book",
        fake_process_book,
    )

    job_ids = []

    for _ in range(3):

        job = manager.start(
            uploaded.book_id
        )

        finished = wait_for_job(
            manager,
            job.job_id,
        )

        assert finished.status == "completed"

        job_ids.append(job.job_id)

    assert manager.get(job_ids[0]) is None

    assert manager.get(job_ids[1]) is not None

    assert manager.get(job_ids[2]) is not None
