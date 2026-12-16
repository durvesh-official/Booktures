
"""Public request and response schemas for the Booktures API."""

from typing import Literal

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


BookStatus = Literal[
    "pending",
    "partial",
    "completed",
    "failed",
]


class HealthResponse(BaseModel):
    """Basic application health information."""

    status: Literal["ok"] = "ok"


class BookResponse(BaseModel):
    """Public catalogue metadata for a stored book."""

    book_id: str = Field(
        pattern=r"^[0-9a-f]{64}$"
    )

    source_name: str

    total_pages: int = Field(ge=1)

    status: BookStatus

    created_at: str

    updated_at: str

    source_available: bool = False
    
    active_job_id: str | None = None
    
    completed_pages: int = Field(ge=0)

    skipped_pages: int = Field(ge=0)

    failed_pages: int = Field(ge=0)

    pending_pages: int = Field(ge=0)

    processed_pages: int = Field(ge=0)

    progress: float = Field(ge=0, le=1)

    is_complete: bool

    can_resume: bool


class UploadResponse(BookResponse):
    """Book metadata returned after uploading a PDF."""

    duplicate: bool


class ErrorResponse(BaseModel):
    """Safe error information returned to API clients."""

    detail: str



JobStatus = Literal[
    "queued",
    "running",
    "completed",
    "failed",
]


class JobResponse(BaseModel):
    """Public snapshot of a generation job."""

    model_config = ConfigDict(
        frozen=True,
    )

    job_id: str

    book_id: str = Field(
        pattern=r"^[0-9a-f]{64}$"
    )

    status: JobStatus = "queued"

    current_page: int | None = Field(
        default=None,
        ge=1,
    )

    total_pages: int = Field(ge=1)

    processed_pages: int = Field(
        default=0,
        ge=0,
    )

    progress: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
    )

    stage: str = "queued"

    error: str | None = None

    created_at: datetime

    started_at: datetime | None = None

    finished_at: datetime | None = None


class PageResponse(BaseModel):
    """Metadata exposed to the book reader."""

    page_number: int = Field(ge=1)

    status: Literal[
        "pending",
        "completed",
        "skipped",
        "failed",
    ]

    original_url: str | None = None

    illustration_url: str | None = None

    message: str | None = None