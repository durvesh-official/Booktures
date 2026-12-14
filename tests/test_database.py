import sqlite3

import pytest

from src.database import Database, SCHEMA_VERSION


BOOK_ID = "a" * 64
CONFIGURATION = "b" * 64


@pytest.fixture
def database(tmp_path):
    return Database(tmp_path / "books")


def insert_book(connection, book_id=BOOK_ID):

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
            "sample.pdf",
            5,
            CONFIGURATION,
        ),
    )


def insert_page(connection, book_id=BOOK_ID):

    connection.execute(
        """
        INSERT INTO pages (
            book_id,
            page_number,
            original_path
        )
        VALUES (?, ?, ?)
        """,
        (
            book_id,
            1,
            "pages/page_001.png",
        ),
    )


def test_database_initialization(database):

    assert database.path.is_file()

    with database.connection() as connection:

        tables = {
            row["name"]
            for row in connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """
            )
        }

        assert tables == {
            "books",
            "pages",
            "narrative_memory",
            "illustration_cache",
        }

        version = connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        assert version == SCHEMA_VERSION


def test_database_initialization_is_idempotent(database):

    with database.transaction() as connection:
        insert_book(connection)

    reopened = Database(database.storage_root)

    with reopened.connection() as connection:

        count = connection.execute(
            "SELECT COUNT(*) FROM books"
        ).fetchone()[0]

        assert count == 1


def test_foreign_keys_enabled(database):

    with database.connection() as connection:

        enabled = connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0]

        assert enabled == 1


def test_book_persistence_across_connections(database):

    with database.transaction() as connection:
        insert_book(connection)

    with database.connection() as connection:

        book = connection.execute(
            """
            SELECT *
            FROM books
            WHERE book_id = ?
            """,
            (BOOK_ID,),
        ).fetchone()

        assert book["book_id"] == BOOK_ID
        assert book["source_name"] == "sample.pdf"
        assert book["total_pages"] == 5
        assert book["status"] == "pending"


def test_duplicate_book_rejected(database):

    with database.transaction() as connection:
        insert_book(connection)

    with pytest.raises(sqlite3.IntegrityError):

        with database.transaction() as connection:
            insert_book(connection)


def test_duplicate_page_rejected(database):

    with database.transaction() as connection:

        insert_book(connection)
        insert_page(connection)

    with pytest.raises(sqlite3.IntegrityError):

        with database.transaction() as connection:
            insert_page(connection)


def test_orphan_page_rejected(database):

    with pytest.raises(sqlite3.IntegrityError):

        with database.transaction() as connection:
            insert_page(connection)


def test_transaction_rollback(database):

    with pytest.raises(RuntimeError, match="Simulated failure"):

        with database.transaction() as connection:

            insert_book(connection)
            insert_page(connection)

            raise RuntimeError("Simulated failure")

    with database.connection() as connection:

        assert connection.execute(
            "SELECT COUNT(*) FROM books"
        ).fetchone()[0] == 0

        assert connection.execute(
            "SELECT COUNT(*) FROM pages"
        ).fetchone()[0] == 0


def test_cascade_deletion(database):

    with database.transaction() as connection:

        insert_book(connection)
        insert_page(connection)

        connection.execute(
            """
            INSERT INTO narrative_memory (
                book_id,
                through_page,
                snapshot_json
            )
            VALUES (?, ?, ?)
            """,
            (BOOK_ID, 0, "{}"),
        )

        connection.execute(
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
            (
                BOOK_ID,
                1,
                CONFIGURATION,
                "c" * 64,
                "illustrations/page_001.png",
                "d" * 64,
                "{}",
            ),
        )

        connection.execute(
            "DELETE FROM books WHERE book_id = ?",
            (BOOK_ID,),
        )

    with database.connection() as connection:

        for table in (
            "books",
            "pages",
            "narrative_memory",
            "illustration_cache",
        ):

            count = connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            assert count == 0


@pytest.mark.parametrize(
    "book_id",
    [
        "",
        "../outside",
        "a" * 63,
        "g" * 64,
    ],
)
def test_invalid_book_id_rejected(database, book_id):

    with pytest.raises(sqlite3.IntegrityError):

        with database.transaction() as connection:
            insert_book(connection, book_id)


def test_unsupported_schema_version(database):

    with database.transaction() as connection:

        connection.execute(
            "PRAGMA user_version = 999"
        )

    with pytest.raises(
        RuntimeError,
        match="Unsupported database schema version",
    ):
        Database(database.storage_root)


def test_unversioned_existing_database_rejected(tmp_path):

    path = tmp_path / "booktures.db"

    connection = sqlite3.connect(path)

    try:
        connection.execute(
            "CREATE TABLE unrelated_data (id INTEGER)"
        )

        connection.commit()

    finally:
        connection.close()

    with pytest.raises(
        RuntimeError,
        match="unversioned database",
    ):
        Database(tmp_path)


def test_connection_closed_after_use(database):

    with database.connection() as connection:

        connection.execute("SELECT 1")

    with pytest.raises(sqlite3.ProgrammingError):

        connection.execute("SELECT 1")


def test_reject_unsafe_database_path(tmp_path):

    path = tmp_path / "booktures.db"

    path.mkdir()

    with pytest.raises(
        ValueError,
        match="Unsafe database file path",
    ):

        Database(tmp_path)

    assert path.is_dir()