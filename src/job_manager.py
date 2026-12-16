
"""Thread-safe background generation jobs for Booktures."""

import logging

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4

from src.api_schemas import JobResponse

from src.book_repository import BookRepository

from src.pipeline import (
    get_configuration_fingerprint,
    process_book,
)

from src.pipeline_schemas import PipelineConfig

from src.progress import ProgressEvent

from src.storage_manager import (
    StorageBusyError,
    get_book_id,
    storage_operation,
)


logger = logging.getLogger(__name__)


MAX_JOB_HISTORY = 100


def _now() -> datetime:
    """Return a timezone-aware UTC timestamp."""

    return datetime.now(timezone.utc)


class JobRejected(RuntimeError):
    """A safe generation request or operation error."""

    def __init__(
        self,
        status_code: int,
        detail: str,
    ):

        super().__init__(detail)

        self.status_code = status_code
        self.detail = detail


class JobManager:
    """Coordinate one background generation job at a time."""

    def __init__(
        self,
        repository: BookRepository,
        *,
        config: PipelineConfig | None = None,
    ):

        self.repository = repository

        self.config = (
            config if config is not None
            else PipelineConfig()
        )

        self._lock = Lock()

        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="booktures",
        )

        self._jobs: dict[str, JobResponse] = {}

        self._active_job_id: str | None = None

        self._closed = False

    # ==========================================
    # Job retrieval
    # ==========================================

    def get(
        self,
        job_id: str,
    ) -> JobResponse | None:
        """Return an immutable snapshot of a job."""

        with self._lock:

            return self._jobs.get(job_id)

    def get_active_job_id(
        self,
        book_id: str,
    ) -> str | None:
        """Return the active job ID for a particular book."""

        with self._lock:

            if self._active_job_id is None:
                return None

            job = self._jobs[self._active_job_id]

            if job.book_id == book_id:
                return job.job_id

            return None

    # ==========================================
    # API mutation coordination
    # ==========================================

    @contextmanager
    def mutation(self):
        """Prevent uploads/deletions during generation.

        Holding this lock also prevents generation submission
        from racing with an API upload or deletion.
        """

        with self._lock:

            if self._closed:
                raise JobRejected(
                    503,
                    "Generation service is shutting down",
                )

            if self._active_job_id is not None:
                raise JobRejected(
                    409,
                    "A generation job is already active",
                )

            yield
            
    @contextmanager
    def reader_access(self):
        """Prevent API deletion during a reader operation.

        Unlike mutation operations, reading is allowed
        while a generation job is active.
        """

        with self._lock:

            yield

    # ==========================================
    # Job creation
    # ==========================================

    def start(
        self,
        book_id: str,
    ) -> JobResponse:
        """Submit a generation or resume job."""

        with self._lock:

            if self._closed:
                raise JobRejected(
                    503,
                    "Generation service is shutting down",
                )

            # Repeated requests for the same active book
            # reuse its existing job instead of creating one.

            if self._active_job_id is not None:

                active = self._jobs[
                    self._active_job_id
                ]

                if active.book_id == book_id:
                    return active

                raise JobRejected(
                    409,
                    "Another book is being generated",
                )

            # Preflight checks also respect the existing
            # cross-process storage operation lock.

            with storage_operation(
                self.repository.storage_root
            ):

                book = self.repository.get_book(
                    book_id
                )

                if book is None:
                    raise JobRejected(
                        404,
                        "Book not found",
                    )

                source = self.repository.get_source_path(
                    book_id
                )

                if not source.is_file():
                    raise JobRejected(
                        409,
                        "Source PDF is unavailable; reupload the original PDF",
                    )

                configuration = (
                    get_configuration_fingerprint(
                        self.config
                    )
                )

                if book["configuration"] != configuration:
                    raise JobRejected(
                        409,
                        "Book processing configuration is incompatible",
                    )

                pages = self.repository.get_pages(
                    book_id
                )

                processed = sum(
                    page["status"] in {
                        "completed",
                        "skipped",
                    }
                    for page in pages
                )

                total_pages = book["total_pages"]

                if processed > total_pages:
                    raise RuntimeError(
                        "Invalid stored book progress"
                    )

            # The pipeline acquires its own storage lock.
            # Release the preflight lock before submission.

            while len(self._jobs) >= MAX_JOB_HISTORY:

                oldest_job_id = next(
                    iter(self._jobs)
                )

                del self._jobs[oldest_job_id]

            job_id = str(uuid4())

            job = JobResponse(
                job_id=job_id,
                book_id=book_id,
                total_pages=total_pages,
                processed_pages=processed,
                progress=processed / total_pages,
                created_at=_now(),
            )

            self._jobs[job_id] = job

            self._active_job_id = job_id

            try:

                self._executor.submit(
                    self._run,
                    job_id,
                    book_id,
                )

            except Exception:

                del self._jobs[job_id]

                self._active_job_id = None

                raise

            return job

    # ==========================================
    # Progress updates
    # ==========================================

    def _on_progress(
        self,
        job_id: str,
        event: ProgressEvent,
    ) -> None:
        """Convert pipeline notifications into job snapshots."""

        with self._lock:

            job = self._jobs[job_id]

            if job.status != "running":
                return

            if (
                event.book_id is not None
                and event.book_id != job.book_id
            ):
                return

            # Preserve already committed progress while
            # the pipeline prepares and restores the PDF.

            if (
                event.stage == "restore"
                and event.status == "completed"
            ):

                processed = event.processed_pages

            else:

                processed = max(
                    job.processed_pages,
                    event.processed_pages,
                )

            processed = min(
                processed,
                job.total_pages,
            )

            self._jobs[job_id] = job.model_copy(
                update={
                    "current_page": event.page_number,
                    "processed_pages": processed,
                    "progress": (
                        processed / job.total_pages
                    ),
                    "stage": event.stage,
                }
            )

            # A failed stage notification is not necessarily
            # the final job outcome. Wait for process_book()
            # to return or raise an exception.

    # ==========================================
    # Terminal job state
    # ==========================================

    def _finish(
        self,
        job_id: str,
        *,
        success: bool,
        processed_pages: int | None = None,
        error: str | None = None,
    ) -> None:
        """Finish the job and release the active reservation."""

        with self._lock:

            job = self._jobs[job_id]

            if job.status in {
                "completed",
                "failed",
            }:
                return

            processed = (
                job.processed_pages
                if processed_pages is None
                else processed_pages
            )

            processed = max(
                0,
                min(processed, job.total_pages),
            )

            self._jobs[job_id] = job.model_copy(
                update={
                    "status": (
                        "completed" if success
                        else "failed"
                    ),
                    "stage": (
                        "completed" if success
                        else "failed"
                    ),
                    "processed_pages": processed,
                    "progress": (
                        processed / job.total_pages
                    ),
                    "current_page": (
                        None if success
                        else job.current_page
                    ),
                    "error": error,
                    "finished_at": _now(),
                }
            )

            # Update terminal state and release the active
            # reservation together, under the same lock.

            if self._active_job_id == job_id:

                self._active_job_id = None

    # ==========================================
    # Background worker
    # ==========================================

    def _run(
        self,
        job_id: str,
        book_id: str,
    ) -> None:
        """Execute the synchronous production pipeline."""

        try:

            with self._lock:

                job = self._jobs[job_id]

                self._jobs[job_id] = job.model_copy(
                    update={
                        "status": "running",
                        "stage": "source_validation",
                        "started_at": _now(),
                    }
                )

            source = self.repository.get_source_path(
                book_id
            )

            # Verify that the managed PDF still matches
            # its content-based identity before processing.

            if (
                not source.is_file()
                or get_book_id(source) != book_id
            ):

                self._finish(
                    job_id,
                    success=False,
                    error=(
                        "Source PDF is missing or damaged; "
                        "reupload the original PDF"
                    ),
                )

                return

            result = process_book(
                pdf_path=source,
                storage_root=self.repository.storage_root,
                config=self.config,
                resume=True,
                on_progress=lambda event: (
                    self._on_progress(
                        job_id,
                        event,
                    )
                ),
            )

            if (
                result.book_id != book_id
                or result.total_pages != job.total_pages
            ):

                raise RuntimeError(
                    "Pipeline returned an unexpected book"
                )

            if result.is_complete:

                self._finish(
                    job_id,
                    success=True,
                    processed_pages=result.processed_pages,
                )

            else:

                self._finish(
                    job_id,
                    success=False,
                    processed_pages=result.processed_pages,
                    error=(
                        "Generation did not complete; "
                        "resume to continue processing"
                    ),
                )

        except StorageBusyError:

            self._finish(
                job_id,
                success=False,
                error=(
                    "Another storage operation is active; "
                    "try again"
                ),
            )

        except Exception as error:

            # Do not expose provider responses, credentials,
            # exception messages or absolute filesystem paths.

            logger.error(
                "Generation job %s failed: %s",
                job_id,
                type(error).__name__,
            )

            self._finish(
                job_id,
                success=False,
                error=(
                    "Generation failed; check server logs "
                    "and resume if appropriate"
                ),
            )

        finally:

            # Ensure an unexpected worker interruption does
            # not leave an active job reserved indefinitely.
            # _finish() does nothing if already terminal.

            self._finish(
                job_id,
                success=False,
                error="Generation worker interrupted",
            )

    # ==========================================
    # Application shutdown
    # ==========================================

    def shutdown(self) -> None:
        """Stop accepting jobs and wait for the active worker."""

        with self._lock:

            self._closed = True

        # Never hold the job lock while waiting for a worker
        # that needs that same lock to finish.

        self._executor.shutdown(
            wait=True,
            cancel_futures=False,
        )
