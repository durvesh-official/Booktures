"""FastAPI application for Booktures."""

import asyncio
import logging

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import (
    FastAPI,
    File,
    HTTPException,
    Path as APIPath,
    Request,
    Response,
    UploadFile,
)

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.api_schemas import (
    BookResponse,
    ErrorResponse,
    HealthResponse,
    JobResponse,
    PageResponse,
    UploadResponse,
)

from src.book_repository import BookRepository

from src.storage_manager import StorageBusyError

from src.upload_manager import (
    MAX_UPLOAD_BYTES,
    MAX_UPLOAD_PAGES,
    UploadManager,
    UploadRejected,
    recover_storage,
)


from src.job_manager import (
    JobManager,
    JobRejected,
)

from src.pipeline import get_configuration_fingerprint



logger = logging.getLogger(__name__)


BookID = Annotated[
    str,
    APIPath(
        pattern=r"^[0-9a-f]{64}$",
        description="SHA-256 identifier of the book",
    ),
]

ReaderBookId = Annotated[
    str,
    APIPath(pattern=r"^[0-9a-f]{64}$"),
]

ReaderPageNumber = Annotated[
    int,
    APIPath(
        ge=1,
        le=2**63 - 1,
    ),
]

def _book_response(
    repository: BookRepository,
    book: dict,
    job_manager: JobManager,
) -> BookResponse:
    """Convert internal catalogue data into a public response."""

    source_path = repository.get_source_path(
        book["book_id"]
    )

    source_available = source_path.is_file()

    completed_pages = book["completed_pages"]

    skipped_pages = book["skipped_pages"]

    failed_pages = book["failed_pages"]

    pending_pages = book["pending_pages"]

    processed_pages = (
        completed_pages + skipped_pages
    )

    total_pages = book["total_pages"]

    is_complete = (
        processed_pages == total_pages
    )

    active_job_id = job_manager.get_active_job_id(
        book["book_id"]
    )

    return BookResponse.model_validate(
        {
            **book,

            "source_available": source_available,

            "active_job_id": active_job_id,

            "completed_pages": completed_pages,

            "skipped_pages": skipped_pages,

            "failed_pages": failed_pages,

            "pending_pages": pending_pages,

            "processed_pages": processed_pages,

            "progress": processed_pages / total_pages,

            "is_complete": is_complete,

            "can_resume": (
                source_available
                and not is_complete
                and active_job_id is None
                and book["configuration"]
                == get_configuration_fingerprint(
                    job_manager.config
                )
            ),
        }
    )


def _page_response(
    repository: BookRepository,
    book_id: str,
    page: dict,
) -> PageResponse:
    """Build a reader-facing page response."""

    number = page["page_number"]

    base_url = (
        f"/books/{book_id}/pages/{number}"
    )

    original_path = (
        repository.get_reader_asset_path(
            book_id,
            page,
            "original",
        )
    )

    illustration_path = (
        repository.get_reader_asset_path(
            book_id,
            page,
            "illustration",
        )
    )

    message = None

    if page["status"] == "skipped":

        message = (
            "No illustration was generated "
            "for this page."
        )

    elif page["status"] == "failed":

        message = (
            "Page processing failed. "
            "Resume generation to retry."
        )

    return PageResponse(
        page_number=number,

        status=page["status"],

        original_url=(
            f"{base_url}/original"
            if original_path is not None
            else None
        ),

        illustration_url=(
            f"{base_url}/illustration"
            if illustration_path is not None
            else None
        ),

        message=message,
    )


def create_app(
    storage_root: str | Path = "storage/books",
    *,
    max_upload_bytes: int = MAX_UPLOAD_BYTES,
    max_upload_pages: int = MAX_UPLOAD_PAGES,
) -> FastAPI:
    """Create an isolated Booktures API application."""

    root = Path(storage_root).resolve()
    # Bound the complete multipart request independently of the PDF file limit.
    upload_request_limit = max_upload_bytes + 1024 * 1024


    @asynccontextmanager
    async def lifespan(app: FastAPI):

        repository = BookRepository(root)

        recover_storage(repository)

        app.state.repository = repository

        upload_manager = UploadManager(
            repository,
            max_bytes=max_upload_bytes,
            max_pages=max_upload_pages,
        )

        app.state.upload_manager = upload_manager

        job_manager = JobManager(
            repository,
            config=upload_manager.config,
        )

        app.state.job_manager = job_manager

        logger.info("Booktures API initialized")

        try:

            yield

        finally:

            await asyncio.to_thread(
                job_manager.shutdown
            )

            logger.info("Booktures API shutting down")


    app = FastAPI(
        title="Booktures API",
        description=(
            "Backend API for the AI-powered "
            "illustrated fiction book reader."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    # ==========================================
    # Request size protection
    # ==========================================

    @app.middleware("http")
    async def check_upload_request_size(
        request: Request,
        call_next,
    ):

        if (
            request.method == "POST"
            and request.url.path.removeprefix(
                request.scope.get("root_path", "")
            ).rstrip("/") == "/books/upload"
        ):

            content_length = request.headers.get(
                "content-length"
            )

            if content_length is not None:

                try:

                    size = int(content_length)
                    if size < 0:
                        raise ValueError("Negative Content-Length")

                except ValueError:

                    return JSONResponse(
                        status_code=400,
                        content={
                            "detail": "Invalid Content-Length"
                        },
                    )

                if size > upload_request_limit:

                    return JSONResponse(
                        status_code=413,
                        content={
                            "detail": "Upload request is too large"
                        },
                    )

        return await call_next(request)

    # ==========================================
    # Error handling
    # ==========================================

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        error: RequestValidationError,
    ):

        return JSONResponse(
            status_code=422,
            content={
                "detail": "Invalid request parameters"
            },
        )

    @app.exception_handler(UploadRejected)
    async def upload_error_handler(
        request: Request,
        error: UploadRejected,
    ):

        return JSONResponse(
            status_code=error.status_code,
            content={
                "detail": error.detail
            },
        )

    @app.exception_handler(StorageBusyError)
    async def storage_busy_handler(
        request: Request,
        error: StorageBusyError,
    ):

        return JSONResponse(
            status_code=409,
            content={
                "detail": "Another storage operation is in progress"
            },
        )
    
    @app.exception_handler(JobRejected)
    async def job_error_handler(
        request: Request,
        error: JobRejected,
    ):

        return JSONResponse(
            status_code=error.status_code,
            content={
                "detail": error.detail
            },
        )


    @app.exception_handler(Exception)
    async def unexpected_error_handler(
        request: Request,
        error: Exception,
    ):

        logger.error(
            "Unexpected API error: %s",
            type(error).__name__,
        )

        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error"
            },
        )

    # ==========================================
    # Health check
    # ==========================================

    @app.get(
        "/health",
        response_model=HealthResponse,
        tags=["Health"],
    )
    def health() -> HealthResponse:

        return HealthResponse()

    # ==========================================
    # PDF upload
    # ==========================================

    @app.post(
        "/books/upload",
        max_body_size=upload_request_limit,
        form_limits={"max_files": 1, "max_fields": 0},
        response_model=UploadResponse,
        status_code=201,
        responses={
            200: {"model": UploadResponse},
            400: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
            413: {"model": ErrorResponse},
            415: {"model": ErrorResponse},
        },
        tags=["Books"],
    )

    
    def upload_book(
        request: Request,
        response: Response,
        file: Annotated[
            UploadFile,
            File(description="Fiction PDF document"),
        ],
    ) -> UploadResponse:

        upload_manager = request.app.state.upload_manager

        job_manager = request.app.state.job_manager

        with job_manager.mutation():

            result = upload_manager.save(
                file.file,
                file.filename,
            )

        response.status_code = (
            200 if result.duplicate else 201
        )

        book_response = _book_response(
            request.app.state.repository,
            result.book,
            job_manager,
        )

        return UploadResponse.model_validate(
            {
                **result.book,
                **book_response.model_dump(),
                "duplicate": result.duplicate,
            }
        )



    # ==========================================
    # Book catalogue
    # ==========================================

    @app.get(
        "/books",
        response_model=list[BookResponse],
        tags=["Books"],
    )
    
    def list_books(
        request: Request,
    ) -> list[BookResponse]:

        repository = request.app.state.repository

        job_manager = request.app.state.job_manager

        return [
            _book_response(
                repository,
                book,
                job_manager,
            )
            for book in repository.list_books()
        ]


    @app.get(
        "/books/{book_id}",
        response_model=BookResponse,
        responses={
            404: {"model": ErrorResponse},
        },
        tags=["Books"],
    )
    
    def get_book(
        book_id: BookID,
        request: Request,
    ) -> BookResponse:

        repository = request.app.state.repository

        job_manager = request.app.state.job_manager

        book = repository.get_book(book_id)

        if book is None:

            raise HTTPException(
                status_code=404,
                detail="Book not found",
            )

        return _book_response(
            repository,
            book,
            job_manager,
        )


    # ==========================================
    # Safe book deletion
    # ==========================================

    @app.delete(
        "/books/{book_id}",
        status_code=204,
        response_class=Response,
        responses={
            404: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
        },
        tags=["Books"],
    )
    
    def delete_book(
        book_id: BookID,
        request: Request,
    ) -> Response:

        repository = request.app.state.repository

        job_manager = request.app.state.job_manager

        with job_manager.mutation():

            deleted = repository.delete_book(
                book_id
            )

        if not deleted:

            raise HTTPException(
                status_code=404,
                detail="Book not found",
            )

        return Response(status_code=204)



    # ==========================================
    # Background generation
    # ==========================================

    @app.post(
        "/books/{book_id}/generate",
        response_model=JobResponse,
        status_code=202,
        responses={
            404: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
        },
        tags=["Generation"],
    )
    def generate_book(
        book_id: BookID,
        request: Request,
    ) -> JobResponse:

        job_manager = request.app.state.job_manager

        return job_manager.start(
            book_id
        )

    # ==========================================
    # Generation job retrieval
    # ==========================================

    @app.get(
        "/jobs/{job_id}",
        response_model=JobResponse,
        responses={
            404: {"model": ErrorResponse},
        },
        tags=["Generation"],
    )
    def get_job(
        job_id: UUID,
        request: Request,
    ) -> JobResponse:

        job_manager = request.app.state.job_manager

        job = job_manager.get(
            str(job_id)
        )

        if job is None:

            raise HTTPException(
                status_code=404,
                detail="Generation job not found",
            )

        return job

    # ==========================================
    # Reader endpoints
    # ==========================================

    @app.get(
        "/books/{book_id}/pages",
        response_model=list[PageResponse],
    )
    def list_pages(
        book_id: ReaderBookId,
        request: Request,
    ):

        repository = request.app.state.repository

        job_manager = request.app.state.job_manager

        with job_manager.reader_access():

            if repository.get_book(book_id) is None:

                raise HTTPException(
                    status_code=404,
                    detail="Book not found",
                )

            pages = repository.get_pages(book_id)

            return [
                _page_response(
                    repository,
                    book_id,
                    page,
                )
                for page in pages
            ]

    @app.get(
        "/books/{book_id}/pages/{page_number}",
        response_model=PageResponse,
    )
    def get_page(
        book_id: ReaderBookId,
        page_number: ReaderPageNumber,
        request: Request,
    ):

        repository = request.app.state.repository

        job_manager = request.app.state.job_manager

        with job_manager.reader_access():

            page = repository.get_page(
                book_id,
                page_number,
            )

            if page is None:

                raise HTTPException(
                    status_code=404,
                    detail="Page not found",
                )

            return _page_response(
                repository,
                book_id,
                page,
            )

    def reader_image_response(
        request: Request,
        book_id: str,
        page_number: int,
        kind: str,
    ) -> Response:

        repository = request.app.state.repository

        job_manager = request.app.state.job_manager

        with job_manager.reader_access():

            page = repository.get_page(
                book_id,
                page_number,
            )

            if page is None:

                raise HTTPException(
                    status_code=404,
                    detail="Page not found",
                )

            contents = repository.read_reader_image(
                book_id,
                page,
                kind,
            )

            if contents is None:

                raise HTTPException(
                    status_code=404,
                    detail="Image not available",
                )

            return Response(
                content=contents,

                media_type="image/png",

                headers={
                    "Cache-Control": "no-store",

                    "X-Content-Type-Options": (
                        "nosniff"
                    ),
                },
            )

    @app.get(
        "/books/{book_id}/pages/{page_number}/original",
        response_class=Response,
        responses={
            200: {
                "content": {
                    "image/png": {}
                }
            }
        },
    )
    def get_original_image(
        book_id: ReaderBookId,
        page_number: ReaderPageNumber,
        request: Request,
    ):

        return reader_image_response(
            request,
            book_id,
            page_number,
            "original",
        )

    @app.get(
        "/books/{book_id}/pages/{page_number}/illustration",
        response_class=Response,
        responses={
            200: {
                "content": {
                    "image/png": {}
                }
            }
        },
    )
    def get_illustration(
        book_id: ReaderBookId,
        page_number: ReaderPageNumber,
        request: Request,
    ):

        return reader_image_response(
            request,
            book_id,
            page_number,
            "illustration",
        )

    return app


app = create_app()
