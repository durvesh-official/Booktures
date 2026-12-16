
"""Persistent PDF upload management for Booktures."""

import math
import os
import logging

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO

import pymupdf

from src.book_repository import BookRepository

from src.pdf_processor import validate_pdf_document

from src.pipeline import get_configuration_fingerprint

from src.pipeline_schemas import PipelineConfig

from src.storage_manager import (
    get_book_id,
    storage_operation,
)


logger = logging.getLogger(__name__)


MAX_UPLOAD_BYTES = 50 * 1024 * 1024

MAX_UPLOAD_PAGES = 300

UPLOAD_CHUNK_SIZE = 1024 * 1024

MAX_RENDER_PIXELS = 16_000_000

MAX_RENDER_DIMENSION = 8192


class UploadRejected(ValueError):
    """A safe, user-facing upload validation error."""

    def __init__(
        self,
        status_code: int,
        detail: str,
    ):

        super().__init__(detail)

        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class UploadResult:
    """Result of saving a validated PDF."""

    book_id: str
    duplicate: bool
    book: dict


def _safe_filename(filename: str | None) -> str:
    """Extract a display filename without filesystem components."""

    name = (filename or "").replace("\\", "/")

    name = name.rsplit("/", 1)[-1]

    name = "".join(
        char
        for char in name
        if ord(char) >= 32 and ord(char) != 127
    ).strip()

    if not name or not name.lower().endswith(".pdf"):
        raise UploadRejected(
            415,
            "Only PDF files are supported",
        )

    # Preserve the extension when limiting display length.
    return name[:-4][:251] + name[-4:]


class UploadManager:
    """Validate and persist uploaded PDFs."""

    def __init__(
        self,
        repository: BookRepository,
        *,
        config: PipelineConfig | None = None,
        max_bytes: int = MAX_UPLOAD_BYTES,
        max_pages: int = MAX_UPLOAD_PAGES,
    ):

        if max_bytes < 1 or max_pages < 1:
            raise ValueError("Invalid upload limits")

        self.repository = repository

        self.storage_root = repository.storage_root

        self.config = (
            config if config is not None
            else PipelineConfig()
        )

        self.max_bytes = max_bytes
        self.max_pages = max_pages


    def _validate_document(
        self,
        path: Path,
    ) -> int:
        """Validate PDF structure and rendering limits."""

        # Read only the permitted number of bytes.
        # Close the filesystem handle before PyMuPDF
        # attempts to parse the document.

        with path.open("rb") as file:

            contents = file.read(
                self.max_bytes + 1
            )

        if not contents:
            raise UploadRejected(
                400,
                "Uploaded file is empty",
            )

        if len(contents) > self.max_bytes:
            raise UploadRejected(
                413,
                "PDF exceeds the upload size limit",
            )

        scale = self.config.render_dpi / 72

        try:

            with pymupdf.open(
                stream=contents,
                filetype="pdf",
            ) as document:

                page_count = validate_pdf_document(
                    document
                )

                if page_count > self.max_pages:
                    raise UploadRejected(
                        413,
                        f"PDF exceeds the {self.max_pages}-page limit",
                    )

                for page in document:

                    width = page.rect.width * scale
                    height = page.rect.height * scale

                    if (
                        not math.isfinite(width)
                        or not math.isfinite(height)
                        or width <= 0
                        or height <= 0
                    ):
                        raise UploadRejected(
                            400,
                            "PDF contains invalid page dimensions",
                        )

                    pixels_w = math.ceil(width)
                    pixels_h = math.ceil(height)

                    if (
                        pixels_w > MAX_RENDER_DIMENSION
                        or pixels_h > MAX_RENDER_DIMENSION
                        or pixels_w * pixels_h > MAX_RENDER_PIXELS
                    ):
                        raise UploadRejected(
                            413,
                            "PDF page exceeds rendering limits",
                        )

                return page_count

        except UploadRejected:
            raise

        except (RuntimeError, ValueError):
            raise UploadRejected(
                400,
                "Invalid, empty or password-protected PDF",
            ) from None


    def save(
        self,
        stream: BinaryIO,
        filename: str | None,
    ) -> UploadResult:
        """Persist a PDF and register its catalogue metadata."""

        source_name = _safe_filename(filename)

        temp_path = None

        # Serialize uploads with processing and deletion.
        with storage_operation(self.storage_root):

            try:

                hasher = sha256()
                size = 0

                with NamedTemporaryFile(
                    mode="wb",
                    dir=self.storage_root,
                    prefix=".upload-",
                    suffix=".tmp",
                    delete=False,
                ) as temp_file:

                    temp_path = Path(temp_file.name)

                    while True:

                        chunk = stream.read(
                            UPLOAD_CHUNK_SIZE
                        )

                        if not chunk:
                            break

                        size += len(chunk)

                        if size > self.max_bytes:
                            raise UploadRejected(
                                413,
                                "PDF exceeds the upload size limit",
                            )

                        hasher.update(chunk)

                        temp_file.write(chunk)

                    if size == 0:
                        raise UploadRejected(
                            400,
                            "Uploaded file is empty",
                        )

                    temp_file.flush()

                    os.fsync(temp_file.fileno())

                page_count = self._validate_document(
                    temp_path
                )

                book_id = hasher.hexdigest()

                if book_id in self.repository.get_pending_deletions():
                    raise UploadRejected(
                        409,
                        "Book deletion must finish before reupload",
                    )

                self.repository.assert_processing_allowed(
                    book_id
                )

                source_path = self.repository.get_source_path(
                    book_id
                )

                existing = self.repository.get_book(
                    book_id
                )

                duplicate = existing is not None

                if existing is not None:

                    if existing["total_pages"] != page_count:
                        raise UploadRejected(
                            409,
                            "Stored book metadata is inconsistent",
                        )

                    # Preserve the original catalogue filename,
                    # configuration and processing state.

                else:

                    # Do not overwrite or misregister orphaned
                    # historical processing artifacts.

                    directory = source_path.parent

                    protected_artifacts = (
                        "checkpoint.json",
                        "analysis",
                        "illustrations",
                        "character_references",
                    )

                    if any(
                        (directory / name).exists()
                        for name in protected_artifacts
                    ):
                        raise UploadRejected(
                            409,
                            "Existing book artifacts require recovery",
                        )

                    configuration = (
                        get_configuration_fingerprint(
                            self.config
                        )
                    )

                    self.repository.register_upload(
                        book_id=book_id,
                        source_name=source_name,
                        total_pages=page_count,
                        configuration=configuration,
                    )

                # Registration happens before publication.
                # An interrupted publication leaves a pending
                # record that can be repaired by reuploading.

                source_path.parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                source_is_valid = (
                    source_path.is_file()
                    and get_book_id(source_path) == book_id
                )

                if not source_is_valid:

                    # Replace a missing or damaged managed source
                    # only with a newly validated matching PDF.

                    os.replace(
                        temp_path,
                        source_path,
                    )

                
                book = self.repository.get_book(book_id)

                if book is None:
                    raise RuntimeError(
                        "Uploaded book registration is missing"
                    )

                return UploadResult(
                    book_id=book_id,
                    duplicate=duplicate,
                    book=book,
                )


            finally:

                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)


def recover_storage(
    repository: BookRepository,
) -> None:
    """Recover interrupted storage operations during API startup."""

    # Public delete_book() acquires its own storage lock.
    # Do not acquire that lock around this loop.

    for book_id in repository.get_pending_deletions():

        repository.delete_book(book_id)

        logger.info(
            "Recovered interrupted book deletion: %s",
            book_id,
        )

    with storage_operation(repository.storage_root):

        # Uploads use the same lock, so active temporary
        # uploads cannot be removed during recovery.

        for path in repository.storage_root.glob(
            ".upload-*.tmp"
        ):

            if (
                path.is_symlink()
                or path.is_junction()
                or not path.is_file()
            ):
                raise ValueError(
                    "Unsafe temporary upload artifact"
                )

            path.unlink()

        reconciled = (
            repository.reconcile_registered_books()
        )

        logger.info(
            "Reconciled %d stale book records",
            reconciled,
        )
