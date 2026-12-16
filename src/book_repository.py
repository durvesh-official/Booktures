"""SQLite-backed catalogue and storage access for Booktures."""

import os
import re
import shutil

from hashlib import sha256
from pathlib import Path

from src.database import Database
from src.schemas import ContextSnapshot
from src.pipeline_schemas import (
    BookCheckpoint,
    PageResult,
    PageWork,
)
from src.page_preparation import PreparedBook

from src.storage_manager import (
    get_book_directory,
    load_json,
    is_valid_png,
    storage_operation,
)

from io import BytesIO
from PIL import Image

def _file_digest(path: Path) -> str:
    """Calculate the SHA-256 digest of a file."""

    hasher = sha256()

    with path.open("rb") as file:

        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b"",
        ):

            hasher.update(chunk)

    return hasher.hexdigest()


def _validate_digest(value: str) -> None:
    """Require a valid SHA-256 hexadecimal digest."""

    if not re.fullmatch(r"[0-9a-f]{64}", value):

        raise ValueError("Invalid SHA-256 digest")


_BOOK_DETAILS_SELECT = """
    SELECT books.*,

        COALESCE(
            page_counts.completed_pages, 0
        ) AS completed_pages,

        COALESCE(
            page_counts.skipped_pages, 0
        ) AS skipped_pages,

        COALESCE(
            page_counts.failed_pages, 0
        ) AS failed_pages,

        COALESCE(
            page_counts.pending_pages, 0
        ) AS pending_pages

    FROM books

    LEFT JOIN (
        SELECT
            book_id,
            SUM(status = 'completed') AS completed_pages,
            SUM(status = 'skipped') AS skipped_pages,
            SUM(status = 'failed') AS failed_pages,
            SUM(status = 'pending') AS pending_pages

        FROM pages
        GROUP BY book_id

    ) AS page_counts

    ON page_counts.book_id = books.book_id
"""


class BookRepository:
    """Manage persistent book metadata and committed pipeline state."""

    def __init__(
        self,
        storage_root: str | Path = "storage/books",
    ) -> None:

        self.database = Database(storage_root)

        self.storage_root = self.database.storage_root

    # ==========================================
    # Managed filesystem paths
    # ==========================================

    def _book_dir(self, book_id: str) -> Path:

        directory = get_book_directory(
            self.storage_root,
            book_id,
        )

        if (
            directory.is_symlink()
            or directory.is_junction()
            or directory.resolve() != directory
        ):

            raise ValueError(
                "Unsafe book storage directory"
            )

        return directory

    def _asset_path(
        self,
        book_id: str,
        relative_path: str,
    ) -> Path:
        """Resolve an asset without escaping its book directory."""

        book_dir = self._book_dir(book_id)

        relative = Path(relative_path)

        if relative.is_absolute() or relative.anchor:

            raise ValueError(
                "Asset path must be relative"
            )

        if ".." in relative.parts:

            raise ValueError(
                "Unsafe asset path"
            )

        path = (book_dir / relative).resolve()

        if not path.is_relative_to(book_dir):

            raise ValueError(
                "Asset path escapes book directory"
            )

        return path

    def _relative_asset_path(
        self,
        book_id: str,
        path: str | Path,
    ) -> str:

        book_dir = self._book_dir(book_id)

        resolved = Path(path).resolve()

        if not resolved.is_relative_to(book_dir):

            raise ValueError(
                "Asset path escapes book directory"
            )

        return resolved.relative_to(
            book_dir
        ).as_posix()

    # ==========================================
    # Book registration
    # ==========================================


    def register_book(
        self,
        book: PreparedBook,
        source_name: str,
        configuration: str,
    ) -> None:
        """Register a prepared book and its pages idempotently."""

        _validate_digest(configuration)

        book_dir = self._book_dir(book.book_id)

        if book.book_dir.resolve() != book_dir:
            raise ValueError(
                "Prepared book directory mismatch"
            )

        if book.total_pages < 1:
            raise ValueError(
                "Book must contain at least one page"
            )

        page_rows = []

        for expected, page in enumerate(
            book.pages,
            start=1,
        ):

            if page.page_number != expected:
                raise ValueError(
                    "Prepared pages must be sequential"
                )

            relative_path = self._relative_asset_path(
                book.book_id,
                page.original_page_path,
            )

            page_rows.append(
                (
                    book.book_id,
                    page.page_number,
                    relative_path,
                )
            )

        self._register_catalogue(
            book_id=book.book_id,
            source_name=source_name,
            total_pages=book.total_pages,
            configuration=configuration,
            page_rows=page_rows,
        )


    def get_source_path(
        self,
        book_id: str,
    ) -> Path:
        """Return the safe managed source PDF location."""

        directory = self._book_dir(book_id)

        if directory.exists() and not directory.is_dir():
            raise ValueError(
                "Unsafe book storage directory"
            )

        path = directory / "source.pdf"

        if (
            path.is_symlink()
            or path.is_junction()
            or path.resolve() != path
            or (
                path.exists()
                and not path.is_file()
            )
        ):
            raise ValueError(
                "Unsafe managed source PDF path"
            )

        return path


    def register_upload(
        self,
        book_id: str,
        source_name: str,
        total_pages: int,
        configuration: str,
    ) -> None:
        """Register a validated PDF before page preparation.

        Page paths are planned locations. Their images
        will be created by the production pipeline.

        The caller must hold the storage operation lock.
        """

        _validate_digest(book_id)
        _validate_digest(configuration)

        self._book_dir(book_id)

        if type(total_pages) is not int or total_pages < 1:
            raise ValueError(
                "Book must contain at least one page"
            )

        page_rows = [
            (
                book_id,
                number,
                f"pages/page_{number:03d}.png",
            )
            for number in range(1, total_pages + 1)
        ]

        self._register_catalogue(
            book_id=book_id,
            source_name=source_name,
            total_pages=total_pages,
            configuration=configuration,
            page_rows=page_rows,
        )

    def _register_catalogue(
        self,
        *,
        book_id: str,
        source_name: str,
        total_pages: int,
        configuration: str,
        page_rows: list[tuple[str, int, str]],
    ) -> None:
        """Shared transactional registration implementation."""

        source_name = Path(source_name).name

        if not source_name.strip():
            raise ValueError("Missing source filename")

        with self.database.transaction() as connection:

            existing = connection.execute(
                """
                SELECT * FROM books
                WHERE book_id = ?
                """,
                (book_id,),
            ).fetchone()

            if existing is not None:

                if existing["status"] == "deleting":
                    raise ValueError(
                        "Book deletion is in progress"
                    )

                if (
                    existing["configuration"] != configuration
                    or existing["total_pages"] != total_pages
                ):
                    raise ValueError(
                        "Book registration configuration mismatch"
                    )

            else:

                connection.execute(
                    """
                    INSERT INTO books (
                        book_id,
                        source_name,
                        total_pages,
                        configuration
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        book_id,
                        source_name,
                        total_pages,
                        configuration,
                    ),
                )

            connection.executemany(
                """
                INSERT INTO pages (
                    book_id,
                    page_number,
                    original_path
                )
                VALUES (?, ?, ?)

                ON CONFLICT(book_id, page_number)
                DO NOTHING
                """,
                page_rows,
            )

            stored_pages = connection.execute(
                """
                SELECT page_number, original_path
                FROM pages
                WHERE book_id = ?
                ORDER BY page_number
                """,
                (book_id,),
            ).fetchall()

            expected_pages = [
                (number, path)
                for _, number, path in page_rows
            ]

            actual_pages = [
                (
                    row["page_number"],
                    row["original_path"],
                )
                for row in stored_pages
            ]

            if actual_pages != expected_pages:
                raise ValueError(
                    "Stored page metadata mismatch"
                )


    # ==========================================
    # Metadata retrieval
    # ==========================================

    def get_book(
        self,
        book_id: str,
    ) -> dict | None:

        _validate_digest(book_id)

        with self.database.connection() as connection:

            row = connection.execute(
                _BOOK_DETAILS_SELECT + """
                WHERE books.book_id = ?
                AND books.status != 'deleting'
                """,
                (book_id,),
            ).fetchone()

            return dict(row) if row is not None else None

    def list_books(self) -> list[dict]:

        with self.database.connection() as connection:

            rows = connection.execute(
                _BOOK_DETAILS_SELECT + """
                WHERE books.status != 'deleting'

                ORDER BY books.created_at DESC,
                         books.book_id
                """
            ).fetchall()

            return [
                dict(row)
                for row in rows
            ]

    def get_pages(
        self,
        book_id: str,
    ) -> list[dict]:

        _validate_digest(book_id)

        with self.database.connection() as connection:

            rows = connection.execute(
                """
                SELECT pages.*
                FROM pages

                JOIN books
                    ON books.book_id = pages.book_id

                WHERE pages.book_id = ?
                AND books.status != 'deleting'

                ORDER BY page_number
                """,
                (book_id,),
            ).fetchall()

        pages = []

        for row in rows:

            page = dict(row)

            result_json = page.pop("result_json")

            page["result"] = (
                PageResult.model_validate_json(
                    result_json
                ).model_dump(mode="json")
                if result_json is not None
                else None
            )

            pages.append(page)

        return pages

    def get_page(
        self,
        book_id: str,
        page_number: int,
    ) -> dict | None:
        """Retrieve one registered page."""

        _validate_digest(book_id)

        if type(page_number) is not int or page_number < 1:

            raise ValueError("Invalid page number")

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT pages.*

                FROM pages

                JOIN books
                    ON books.book_id = pages.book_id

                WHERE pages.book_id = ?
                AND pages.page_number = ?
                AND books.status != 'deleting'
                """,
                (
                    book_id,
                    page_number,
                ),
            ).fetchone()

        if row is None:

            return None

        page = dict(row)

        result_json = page.pop("result_json")

        page["result"] = (
            PageResult.model_validate_json(
                result_json
            ).model_dump(mode="json")
            if result_json is not None
            else None
        )

        return page

    def get_reader_asset_path(
        self,
        book_id: str,
        page: dict,
        kind: str,
    ) -> Path | None:
        """Resolve an existing managed reader image."""

        if page["book_id"] != book_id:

            return None

        page_number = page["page_number"]

        if kind == "original":

            expected = (
                f"pages/page_{page_number:03d}.png"
            )

            relative = page["original_path"]

        elif kind == "illustration":

            if page["status"] != "completed":

                return None

            result = page["result"]

            if result is None:

                return None

            expected = (
                f"illustrations/page_{page_number:03d}.png"
            )

            relative = result["illustration_path"]

        else:

            raise ValueError("Invalid reader asset type")

        if relative != expected:

            return None

        try:

            book_dir = self._book_dir(book_id)

            path = book_dir / expected

            if (
                path.parent.is_symlink()
                or path.parent.is_junction()
                or path.is_symlink()
                or path.is_junction()
                or path.resolve() != path
                or not path.is_file()
            ):

                return None

            return path

        except (OSError, ValueError, RuntimeError):

            return None

    def read_reader_image(
        self,
        book_id: str,
        page: dict,
        kind: str,
    ) -> bytes | None:
        """Read a safe original or committed illustration."""

        path = self.get_reader_asset_path(
            book_id,
            page,
            kind,
        )

        if path is None:

            return None

        cache_row = None

        if kind == "illustration":

            with self.database.connection() as connection:

                cache_row = connection.execute(
                    """
                    SELECT
                        configuration,
                        input_fingerprint,
                        asset_digest

                    FROM illustration_cache

                    WHERE book_id = ?
                    AND page_number = ?
                    """,
                    (
                        book_id,
                        page["page_number"],
                    ),
                ).fetchone()

            if cache_row is None:

                return None

            cached_path = self.get_cached_illustration(
                book_id,
                page["page_number"],
                cache_row["configuration"],
                cache_row["input_fingerprint"],
            )

            if cached_path != path:

                return None

        try:

            # Bound memory consumption for image responses.
            max_bytes = 128 * 1024 * 1024

            with path.open("rb") as file:

                contents = file.read(max_bytes + 1)

            if not contents or len(contents) > max_bytes:

                return None

            if cache_row is not None:

                if sha256(contents).hexdigest() != (
                    cache_row["asset_digest"]
                ):

                    return None

            else:

                with Image.open(
                    BytesIO(contents)
                ) as image:

                    if image.format != "PNG":

                        return None

                    image.verify()

                with Image.open(
                    BytesIO(contents)
                ) as image:

                    image.load()

            return contents

        except (
            OSError,
            ValueError,
            RuntimeError,
            Image.DecompressionBombError,
        ):

            return None


    # ==========================================
    # Illustration cache metadata
    # ==========================================

    def _build_cache_row(
        self,
        book_id: str,
        configuration: str,
        page: PageResult,
    ) -> tuple:

        number = page.page_number

        relative_path = (
            f"illustrations/page_{number:03d}.png"
        )

        illustration = self._asset_path(
            book_id,
            relative_path,
        )

        if (
            page.illustration_path is None
            or Path(page.illustration_path).resolve()
            != illustration
        ):

            raise ValueError(
                "Checkpoint illustration path mismatch"
            )

        if not is_valid_png(illustration):

            raise ValueError(
                f"Illustration missing or corrupt: "
                f"page {number}"
            )

        analysis_path = self._asset_path(
            book_id,
            f"analysis/page_{number:03d}.json",
        )

        work = PageWork.model_validate(
            load_json(analysis_path)
        )

        if (
            work.generation is None
            or work.analysis.scene is None
        ):

            raise ValueError(
                "Missing compatible generation metadata"
            )

        generation = work.generation

        if len(generation.reference_files) != len(
            generation.reference_hashes
        ):

            raise ValueError(
                "Generation reference metadata mismatch"
            )

        for digest in generation.reference_hashes:

            _validate_digest(digest)

        return (
            book_id,
            number,
            configuration,
            work.input_fingerprint,
            relative_path,
            _file_digest(illustration),
            generation.model_dump_json(),
        )

    def get_cached_illustration(
        self,
        book_id: str,
        page_number: int,
        configuration: str,
        input_fingerprint: str,
    ) -> Path | None:
        """Return a valid matching illustration or a cache miss."""

        _validate_digest(book_id)
        _validate_digest(configuration)
        _validate_digest(input_fingerprint)

        if type(page_number) is not int or page_number < 1:

            raise ValueError("Invalid page number")

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT illustration_cache.*

                FROM illustration_cache

                JOIN books
                    ON books.book_id =
                       illustration_cache.book_id

                JOIN pages
                    ON pages.book_id =
                       illustration_cache.book_id
                    AND pages.page_number =
                        illustration_cache.page_number

                WHERE illustration_cache.book_id = ?

                AND illustration_cache.page_number = ?

                AND illustration_cache.configuration = ?

                AND illustration_cache.input_fingerprint = ?

                AND books.configuration =
                    illustration_cache.configuration

                AND books.status != 'deleting'

                AND pages.status = 'completed'
                """,
                (
                    book_id,
                    page_number,
                    configuration,
                    input_fingerprint,
                ),
            ).fetchone()

        if row is None:

            return None

        try:

            path = self._asset_path(
                book_id,
                row["illustration_path"],
            )

            expected = self._asset_path(
                book_id,
                f"illustrations/page_{page_number:03d}.png",
            )

            if path != expected:

                return None

            if not is_valid_png(path):

                return None

            if _file_digest(path) != row["asset_digest"]:

                return None

            analysis_path = self._asset_path(
                book_id,
                f"analysis/page_{page_number:03d}.json",
            )

            work = PageWork.model_validate(
                load_json(analysis_path)
            )

            if (
                work.analysis.scene is None
                or work.generation is None
                or work.input_fingerprint != input_fingerprint
                or work.generation.model_dump_json()
                != row["generation_json"]
            ):

                return None

            return path

        except (OSError, ValueError, RuntimeError):

            return None

    # ==========================================
    # Checkpoint synchronization
    # ==========================================

    
    def sync_checkpoint(
        self,
        book_id: str,
        *,
        previous_digest: str | None = None,
    ) -> str:
        """Synchronize the authoritative checkpoint into SQLite.

        Without a previous digest, rebuild the full projection.

        With a previous digest, commit exactly one new page
        from an already synchronized pipeline state.
        """

        if previous_digest is not None:
            _validate_digest(previous_digest)

        checkpoint_path = self._asset_path(
            book_id,
            "checkpoint.json",
        )

        checkpoint_bytes = checkpoint_path.read_bytes()

        checkpoint = BookCheckpoint.model_validate_json(
            checkpoint_bytes
        )

        checkpoint_digest = sha256(
            checkpoint_bytes
        ).hexdigest()

        result = checkpoint.result

        if result.book_id != book_id:

            raise ValueError(
                "Checkpoint book ID mismatch"
            )

        if result.is_complete:

            status = "completed"

        elif result.failed_pages:

            status = "failed"

        elif result.processed_pages:

            status = "partial"

        else:

            status = "pending"

        incremental = previous_digest is not None

        with self.database.transaction() as connection:

            book = connection.execute(
                """
                SELECT *
                FROM books
                WHERE book_id = ?
                """,
                (book_id,),
            ).fetchone()

            if book is None:

                raise ValueError(
                    "Book is not registered"
                )

            if book["status"] == "deleting":

                raise ValueError(
                    "Book deletion is in progress"
                )

            if (
                book["configuration"]
                != checkpoint.configuration

                or book["total_pages"]
                != result.total_pages
            ):

                raise ValueError(
                    "Checkpoint configuration mismatch"
                )

            if incremental:

                # Verify that the caller is advancing the
                # exact previously synchronized checkpoint.

                if (
                    book["checkpoint_digest"]
                    != previous_digest
                ):

                    raise ValueError(
                        "Previous checkpoint digest mismatch"
                    )

                previous_memory = connection.execute(
                    """
                    SELECT through_page
                    FROM narrative_memory
                    WHERE book_id = ?
                    """,
                    (book_id,),
                ).fetchone()

                if (
                    previous_memory is None
                    or not result.pages
                    or book["status"] == "completed"
                ):

                    raise ValueError(
                        "Invalid incremental checkpoint state"
                    )

                previous_page = (
                    previous_memory["through_page"]
                )

                if (
                    result.pages[-1].page_number
                    != previous_page + 1
                ):

                    raise ValueError(
                        "Incremental checkpoint must advance "
                        "exactly one page"
                    )

                expected_through_page = (
                    previous_page
                    if result.pages[-1].status == "failed"
                    else previous_page + 1
                )

                if (
                    checkpoint.context.through_page
                    != expected_through_page
                ):

                    raise ValueError(
                        "Incremental narrative position mismatch"
                    )

                pages_to_sync = result.pages[-1:]

            else:

                # Full recovery or completed-book replay.

                pages_to_sync = result.pages

            registered = connection.execute(
                """
                SELECT
                    page_number,
                    original_path,
                    status,
                    result_json

                FROM pages

                WHERE book_id = ?
                ORDER BY page_number
                """,
                (book_id,),
            ).fetchall()

            if [
                row["page_number"]
                for row in registered
            ] != list(
                range(1, result.total_pages + 1)
            ):

                raise ValueError(
                    "Registered page metadata is incomplete"
                )

            existing_pages = {
                row["page_number"]: row
                for row in registered
            }

            if incremental:

                # Confirm that the already committed prefix
                # has not changed. This checks metadata only,
                # not previous image files.

                for page in result.pages[:-1]:

                    stored = existing_pages[
                        page.page_number
                    ]

                    if (
                        stored["status"] != page.status
                        or stored["result_json"] is None
                    ):

                        raise ValueError(
                            "Committed page status mismatch"
                        )

                    payload = page.model_dump(mode="json")

                    payload["original_page_path"] = (
                        self._relative_asset_path(
                            book_id,
                            page.original_page_path,
                        )
                    )

                    if page.illustration_path is not None:

                        payload["illustration_path"] = (
                            self._relative_asset_path(
                                book_id,
                                page.illustration_path,
                            )
                        )

                    if (
                        PageResult.model_validate(payload)
                        != PageResult.model_validate_json(
                            stored["result_json"]
                        )
                    ):

                        raise ValueError(
                            "Committed page metadata mismatch"
                        )

                last_status = existing_pages[
                    result.pages[-1].page_number
                ]["status"]

                if last_status not in {
                    "pending",
                    "failed",
                }:

                    raise ValueError(
                        "Incremental update targets a "
                        "previously committed page"
                    )

            # Preserve existing integrity information during
            # full reconciliation. Do not silently accept a
            # different image for an already committed page.

            existing_cache = {}

            if not incremental:

                rows = connection.execute(
                    """
                    SELECT *
                    FROM illustration_cache
                    WHERE book_id = ?
                    """,
                    (book_id,),
                ).fetchall()

                existing_cache = {
                    row["page_number"]: row
                    for row in rows
                }

            page_rows = []
            cache_rows = []

            for page in pages_to_sync:

                stored = existing_pages[
                    page.page_number
                ]

                original_path = stored["original_path"]

                expected_original = self._asset_path(
                    book_id,
                    original_path,
                )

                if (
                    page.original_page_path is None
                    or Path(
                        page.original_page_path
                    ).resolve() != expected_original
                ):

                    raise ValueError(
                        "Checkpoint original path mismatch"
                    )

                if not is_valid_png(expected_original):

                    raise ValueError(
                        "Original page image missing or corrupt"
                    )

                payload = page.model_dump(mode="json")

                payload["original_page_path"] = (
                    original_path
                )

                if page.status == "completed":

                    cache_row = self._build_cache_row(
                        book_id,
                        checkpoint.configuration,
                        page,
                    )

                    old_cache = existing_cache.get(
                        page.page_number
                    )

                    if old_cache is not None:

                        fields = (
                            "book_id",
                            "page_number",
                            "configuration",
                            "input_fingerprint",
                            "illustration_path",
                            "asset_digest",
                            "generation_json",
                        )

                        previous_row = tuple(
                            old_cache[field]
                            for field in fields
                        )

                        if previous_row != cache_row:

                            raise ValueError(
                                "Committed illustration "
                                "cache integrity mismatch: "
                                f"page {page.page_number}"
                            )

                    cache_rows.append(cache_row)

                    payload["illustration_path"] = (
                        cache_row[4]
                    )

                stored_result = PageResult.model_validate(
                    payload
                )

                page_rows.append(
                    (
                        page.status,
                        stored_result.model_dump_json(),
                        book_id,
                        page.page_number,
                    )
                )

            if incremental:

                # Replace only the current page's cache entry.

                connection.execute(
                    """
                    DELETE FROM illustration_cache
                    WHERE book_id = ?
                    AND page_number = ?
                    """,
                    (
                        book_id,
                        result.pages[-1].page_number,
                    ),
                )

            else:

                # Rebuild the complete database projection.

                connection.execute(
                    """
                    UPDATE pages

                    SET status = 'pending',
                        result_json = NULL

                    WHERE book_id = ?
                    """,
                    (book_id,),
                )

                connection.execute(
                    """
                    DELETE FROM illustration_cache
                    WHERE book_id = ?
                    """,
                    (book_id,),
                )

            connection.executemany(
                """
                UPDATE pages

                SET status = ?,
                    result_json = ?

                WHERE book_id = ?
                AND page_number = ?
                """,
                page_rows,
            )

            connection.executemany(
                """
                INSERT INTO illustration_cache (
                    book_id,
                    page_number,
                    configuration,
                    input_fingerprint,
                    illustration_path,
                    asset_digest,
                    generation_json
                )

                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                cache_rows,
            )

            connection.execute(
                """
                INSERT INTO narrative_memory (
                    book_id,
                    through_page,
                    snapshot_json
                )

                VALUES (?, ?, ?)

                ON CONFLICT(book_id)

                DO UPDATE SET
                    through_page =
                        excluded.through_page,

                    snapshot_json =
                        excluded.snapshot_json,

                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    book_id,
                    checkpoint.context.through_page,
                    checkpoint.context.model_dump_json(),
                ),
            )

            connection.execute(
                """
                UPDATE books

                SET status = ?,
                    checkpoint_digest = ?,
                    updated_at = CURRENT_TIMESTAMP

                WHERE book_id = ?
                """,
                (
                    status,
                    checkpoint_digest,
                    book_id,
                ),
            )

        return checkpoint_digest


    # ==========================================
    # Narrative memory retrieval
    # ==========================================

    def get_memory(
        self,
        book_id: str,
    ) -> ContextSnapshot | None:
        """Retrieve the latest committed narrative snapshot."""

        _validate_digest(book_id)

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT narrative_memory.*

                FROM narrative_memory

                JOIN books
                    ON books.book_id =
                       narrative_memory.book_id

                WHERE narrative_memory.book_id = ?

                AND books.status != 'deleting'
                """,
                (book_id,),
            ).fetchone()

        if row is None:

            return None

        snapshot = ContextSnapshot.model_validate_json(
            row["snapshot_json"]
        )

        if snapshot.through_page != row["through_page"]:

            raise ValueError(
                "Stored narrative position mismatch"
            )

        return snapshot


    # ==========================================
    # Processing and deletion coordination
    # ==========================================


    def assert_processing_allowed(
        self,
        book_id: str,
    ) -> None:
        """Reject unsafe or incompletely deleted books."""

        directory = self._book_dir(book_id)

        with self.database.connection() as connection:

            row = connection.execute(
                """
                SELECT status
                FROM books
                WHERE book_id = ?
                """,
                (book_id,),
            ).fetchone()

        if (
            row is not None
            and row["status"] == "deleting"
        ):

            raise ValueError(
                "Book deletion is in progress. "
                "Complete the deletion before processing again."
            )

        if not directory.exists():

            return

        if not directory.is_dir():

            raise ValueError(
                "Book storage path is not a directory"
            )

        def raise_walk_error(error):

            raise error

        # Reject redirected directories and files before
        # PDF preparation or AI artifact writes can begin.

        for parent, directories, files in os.walk(
            directory,
            followlinks=False,
            onerror=raise_walk_error,
        ):

            for name in directories + files:

                path = Path(parent) / name

                if (
                    path.is_symlink()
                    or path.is_junction()
                ):

                    raise ValueError(
                        "Unsafe linked artifact in "
                        "book storage"
                    )


    def get_pending_deletions(self) -> list[str]:
        """Return books whose deletion has not finished."""

        with self.database.connection() as connection:

            rows = connection.execute(
                """
                SELECT book_id
                FROM books
                WHERE status = 'deleting'
                ORDER BY book_id
                """
            ).fetchall()

        return [
            row["book_id"]
            for row in rows
        ]

    # ==========================================
    # Safe book deletion
    # ==========================================

    def delete_book(
        self,
        book_id: str,
    ) -> bool:
        """Delete a registered book and its managed artifacts.

        Returns True when deletion succeeds.

        Returns False when the book is not registered.

        Interrupted deletions can be retried safely.
        """

        _validate_digest(book_id)

        with storage_operation(self.storage_root):

            directory = self._book_dir(book_id)

            # ==================================
            # 1. Mark deletion as in progress
            # ==================================

            with self.database.transaction() as connection:

                row = connection.execute(
                    """
                    SELECT status
                    FROM books
                    WHERE book_id = ?
                    """,
                    (book_id,),
                ).fetchone()

                if row is None:

                    return False

                if (
                    directory.exists()
                    and not directory.is_dir()
                ):

                    raise ValueError(
                        "Book storage path is not a directory"
                    )

                connection.execute(
                    """
                    UPDATE books

                    SET status = 'deleting',
                        updated_at = CURRENT_TIMESTAMP

                    WHERE book_id = ?
                    """,
                    (book_id,),
                )

            # ==================================
            # 2. Remove managed filesystem data
            # ==================================

            # Recheck the directory before recursive deletion.
            directory = self._book_dir(book_id)

            if directory.exists():

                if not directory.is_dir():

                    raise ValueError(
                        "Book storage path is not a directory"
                    )

                shutil.rmtree(directory)

            # ==================================
            # 3. Delete associated database state
            # ==================================

            with self.database.transaction() as connection:

                cursor = connection.execute(
                    """
                    DELETE FROM books

                    WHERE book_id = ?
                    AND status = 'deleting'
                    """,
                    (book_id,),
                )

                if cursor.rowcount != 1:

                    raise RuntimeError(
                        "Unexpected book deletion state"
                    )

            return True


    def reconcile_registered_books(self) -> int:
        """Reconcile stale SQLite projections without AI requests.

        The caller must hold the storage operation lock.
        """

        reconciled = 0

        for book in self.list_books():

            book_id = book["book_id"]

            directory = self._book_dir(book_id)

            checkpoint_path = directory / "checkpoint.json"

            if (
                checkpoint_path.is_symlink()
                or checkpoint_path.is_junction()
                or checkpoint_path.resolve() != checkpoint_path
                or (
                    checkpoint_path.exists()
                    and not checkpoint_path.is_file()
                )
            ):
                raise ValueError(
                    "Unsafe book checkpoint path"
                )

            if not checkpoint_path.exists():

                if (
                    book["checkpoint_digest"] is not None
                    or book["status"] != "pending"
                ):
                    raise ValueError(
                        "Committed book checkpoint is missing"
                    )

                # Uploaded or prepared but unprocessed book.
                continue

            digest = _file_digest(checkpoint_path)

            if digest == book["checkpoint_digest"]:
                continue

            self.assert_processing_allowed(book_id)

            self.sync_checkpoint(book_id)

            reconciled += 1

        return reconciled
