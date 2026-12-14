import sqlite3

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA_VERSION = 1
DATABASE_FILENAME = "booktures.db"


_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS books (
        book_id TEXT PRIMARY KEY
            CHECK (
                length(book_id) = 64
                AND book_id NOT GLOB '*[^0-9a-f]*'
            ),

        source_name TEXT NOT NULL,

        total_pages INTEGER NOT NULL
            CHECK (total_pages > 0),

        configuration TEXT NOT NULL
            CHECK (
                length(configuration) = 64
                AND configuration NOT GLOB '*[^0-9a-f]*'
            ),

        status TEXT NOT NULL DEFAULT 'pending'
            CHECK (
                status IN (
                    'pending',
                    'partial',
                    'completed',
                    'failed',
                    'deleting'
                )
            ),

        checkpoint_digest TEXT,

        created_at TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        updated_at TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP
    )
    """,

    """
    CREATE TABLE IF NOT EXISTS pages (
        book_id TEXT NOT NULL,

        page_number INTEGER NOT NULL
            CHECK (page_number >= 1),

        status TEXT NOT NULL DEFAULT 'pending'
            CHECK (
                status IN (
                    'pending',
                    'completed',
                    'skipped',
                    'failed'
                )
            ),

        original_path TEXT NOT NULL,

        result_json TEXT,

        PRIMARY KEY (book_id, page_number),

        FOREIGN KEY (book_id)
            REFERENCES books(book_id)
            ON DELETE CASCADE,

        CHECK (
            (status = 'pending' AND result_json IS NULL)
            OR
            (status != 'pending' AND result_json IS NOT NULL)
        )
    )
    """,

    """
    CREATE TABLE IF NOT EXISTS narrative_memory (
        book_id TEXT PRIMARY KEY,

        through_page INTEGER NOT NULL
            CHECK (through_page >= 0),

        snapshot_json TEXT NOT NULL,

        updated_at TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY (book_id)
            REFERENCES books(book_id)
            ON DELETE CASCADE
    )
    """,

    """
    CREATE TABLE IF NOT EXISTS illustration_cache (
        book_id TEXT NOT NULL,

        page_number INTEGER NOT NULL,

        configuration TEXT NOT NULL
            CHECK (
                length(configuration) = 64
                AND configuration NOT GLOB '*[^0-9a-f]*'
            ),

        input_fingerprint TEXT NOT NULL
            CHECK (
                length(input_fingerprint) = 64
                AND input_fingerprint NOT GLOB '*[^0-9a-f]*'
            ),

        illustration_path TEXT NOT NULL,

        asset_digest TEXT NOT NULL
            CHECK (
                length(asset_digest) = 64
                AND asset_digest NOT GLOB '*[^0-9a-f]*'
            ),

        generation_json TEXT NOT NULL,

        created_at TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        PRIMARY KEY (book_id, page_number),

        FOREIGN KEY (book_id, page_number)
            REFERENCES pages(book_id, page_number)
            ON DELETE CASCADE
    )
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_books_status
    ON books(status)
    """,
)


class Database:
    """Manage SQLite connections and transactional storage."""

    def __init__(
        self,
        storage_root: str | Path = "storage/books",
    ) -> None:

        self.storage_root = Path(storage_root).resolve()

        self.storage_root.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.path = self.storage_root / DATABASE_FILENAME

        if (
            self.path.is_symlink()
            or self.path.is_junction()
            or (
                self.path.exists()
                and not self.path.is_file()
            )
        ):

            raise ValueError(
                "Unsafe database file path"
            )

        self.initialize()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Open and reliably close a database connection."""

        connection = sqlite3.connect(
            self.path,
            timeout=10.0,
            isolation_level=None,
        )

        try:
            connection.row_factory = sqlite3.Row

            connection.execute("PRAGMA foreign_keys = ON")

            connection.execute("PRAGMA busy_timeout = 10000")

            connection.execute("PRAGMA synchronous = FULL")

            yield connection

        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Commit all operations together or roll them back."""

        with self.connection() as connection:

            connection.execute("BEGIN IMMEDIATE")

            try:
                yield connection

                connection.commit()

            except BaseException:

                connection.rollback()

                raise

    def initialize(self) -> None:
        """Create the schema or validate its supported version."""

        with self.transaction() as connection:

            version = connection.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            if version == SCHEMA_VERSION:
                return

            if version != 0:
                raise RuntimeError(
                    f"Unsupported database schema version: "
                    f"{version}. Expected {SCHEMA_VERSION}."
                )

            existing_tables = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                AND name NOT LIKE 'sqlite_%'
                """
            ).fetchall()

            if existing_tables:
                raise RuntimeError(
                    "Cannot initialize an existing "
                    "unversioned database."
                )

            for statement in _SCHEMA_STATEMENTS:
                connection.execute(statement)

            connection.execute(
                f"PRAGMA user_version = {SCHEMA_VERSION}"
            )
