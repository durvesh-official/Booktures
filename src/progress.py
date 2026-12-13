import logging

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from time import perf_counter
from typing import Literal


logger = logging.getLogger(__name__)


ProgressStatus = Literal[
    "started",
    "completed",
    "skipped",
    "failed",
    "reused"
]


@dataclass(frozen=True, slots=True)
class ProgressEvent:
    """Immutable processing progress notification."""

    stage: str
    status: ProgressStatus

    book_id: str | None

    page_number: int | None
    total_pages: int | None

    processed_pages: int

    elapsed_seconds: float

    stage_seconds: float | None = None

    error_type: str | None = None

    @property
    def progress(self) -> float:

        if not self.total_pages:
            return 0.0

        return self.processed_pages / self.total_pages


ProgressCallback = Callable[[ProgressEvent], None]


class ProgressReporter:
    """Emit progress notifications without coupling to a UI."""

    def __init__(
        self,
        callback: ProgressCallback | None = None
    ):

        self._callback = callback

        self._started_at = perf_counter()

        self.book_id: str | None = None
        self.page_number: int | None = None
        self.total_pages: int | None = None

        self.processed_pages = 0

        self.failure_stage: str | None = None

    def emit(
        self,
        stage: str,
        status: ProgressStatus,
        *,
        duration: float | None = None,
        error_type: str | None = None
    ) -> None:
        """Deliver an immutable progress event."""

        if self._callback is None:
            return

        event = ProgressEvent(
            stage=stage,
            status=status,
            book_id=self.book_id,
            page_number=self.page_number,
            total_pages=self.total_pages,
            processed_pages=self.processed_pages,
            elapsed_seconds=(
                perf_counter() - self._started_at
            ),
            stage_seconds=duration,
            error_type=error_type
        )

        try:

            self._callback(event)

        except Exception:

            # A broken frontend must not interrupt
            # processing or consume additional API credits.
            self._callback = None

            logger.warning(
                "Progress callback failed and was disabled"
            )

    @contextmanager
    def stage(self, name: str):
        """Measure and report an individual processing stage."""

        started_at = perf_counter()

        self.emit(name, "started")

        try:

            yield

        except Exception as error:

            self.failure_stage = name

            self.emit(
                name,
                "failed",
                duration=perf_counter() - started_at,
                error_type=type(error).__name__
            )

            raise

        else:

            self.emit(
                name,
                "completed",
                duration=perf_counter() - started_at
            )
