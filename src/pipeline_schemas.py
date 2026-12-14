from typing import Literal

from src.schemas import ContextSnapshot, PageAnalysis

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.character_references import DEFAULT_PORTRAIT_BUDGET


class PipelineConfig(BaseModel):
    """Configuration for processing a book."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True
    )

    render_dpi: int = Field(default=150, gt=0)

    max_portraits: int = Field(
        default=DEFAULT_PORTRAIT_BUDGET,
        ge=0
    )


class PageResult(BaseModel):
    """Processing outcome of an individual book page."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    page_number: int = Field(ge=1)

    status: Literal["completed", "skipped", "failed"]

    original_page_path: str | None = None
    illustration_path: str | None = None
    message: str | None = None

    failure_stage: str | None = None
    error_type: str | None = None

    @model_validator(mode="after")
    def validate_result(self):

        if self.status != "failed":

            if (
                self.failure_stage is not None
                or self.error_type is not None
            ):

                raise ValueError(
                    "Only failed pages can contain "
                    "failure diagnostics"
                )

        if self.status == "completed":

            if not self.original_page_path:
                raise ValueError(
                    "Completed page requires an original page image"
                )

            if not self.illustration_path:
                raise ValueError(
                    "Completed page requires an illustration"
                )

        elif self.status == "skipped":

            if not self.original_page_path:
                raise ValueError(
                    "Skipped page requires an original page image"
                )

        if self.status != "completed":

            if self.illustration_path is not None:
                raise ValueError(
                    "Incomplete page cannot have an illustration"
                )

            if not self.message or not self.message.strip():
                raise ValueError(
                    "Skipped or failed page requires a reason"
                )

        return self


class BookResult(BaseModel):
    """Overall processing outcome of a book."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    book_id: str = Field(min_length=1)
    total_pages: int = Field(ge=1)

    pages: list[PageResult] = Field(default_factory=list)

    @property
    def completed_pages(self) -> int:

        return sum(
            page.status == "completed"
            for page in self.pages
        )

    @property
    def skipped_pages(self) -> int:

        return sum(
            page.status == "skipped"
            for page in self.pages
        )

    @property
    def failed_pages(self) -> int:

        return sum(
            page.status == "failed"
            for page in self.pages
        )

    @property
    def processed_pages(self) -> int:

        return self.completed_pages + self.skipped_pages

    @property
    def progress(self) -> float:

        return self.processed_pages / self.total_pages

    @property
    def is_complete(self) -> bool:

        return self.processed_pages == self.total_pages

    @model_validator(mode="after")
    def validate_pages(self):

        if len(self.pages) > self.total_pages:
            raise ValueError(
                "Page results exceed total book pages"
            )

        for index, page in enumerate(self.pages, start=1):

            if page.page_number != index:
                raise ValueError(
                    "Page results must be sequential"
                )

            if page.status == "failed" and index != len(self.pages):
                raise ValueError(
                    "Processing cannot continue after a failed page"
                )

        return self



class BookCheckpoint(BaseModel):
    """Persistent processing state for one book."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    version: Literal[1] = 1

    configuration: str = Field(
        pattern=r"^[0-9a-f]{64}$"
    )

    result: BookResult

    context: ContextSnapshot

    @model_validator(mode="after")
    def validate_checkpoint(self):

        if (
            self.context.through_page
            != self.result.processed_pages
        ):

            raise ValueError(
                "Checkpoint narrative position "
                "does not match processed pages"
            )

        return self


class GenerationMetadata(BaseModel):
    """Metadata recorded before illustration generation."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    prompt: str = Field(min_length=1)

    reference_files: list[str]

    reference_hashes: list[str]


class PageWork(BaseModel):
    """Persistent intermediate state of a narrative page."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    version: Literal[1] = 1

    input_fingerprint: str = Field(
        pattern=r"^[0-9a-f]{64}$"
    )

    analysis: PageAnalysis

    generation: GenerationMetadata | None = None