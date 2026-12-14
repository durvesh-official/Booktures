import json
import os
import re
import errno

from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image


def get_book_id(pdf_path: str | Path) -> str:
    """Generate a stable SHA-256 identifier from file contents."""

    hasher = sha256()

    with open(pdf_path, "rb") as file:

        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b""
        ):
            hasher.update(chunk)

    return hasher.hexdigest()


def get_book_directory(
    storage_root: str | Path,
    book_id: str
) -> Path:
    """Return an isolated storage path for a book."""

    if not re.fullmatch(r"[0-9a-f]{64}", book_id):

        raise ValueError("Invalid book ID")

    return Path(storage_root) / book_id


@contextmanager
def _atomic_writer(
    file_path: str | Path,
    mode: str
):
    """Write through a temporary file before atomic replacement."""

    path = Path(file_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_path = None

    try:

        with NamedTemporaryFile(
            mode=mode,
            encoding="utf-8" if mode == "w" else None,
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False
        ) as file:

            temp_path = Path(file.name)

            yield file

            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_path, path)

    finally:

        if temp_path is not None:

            temp_path.unlink(missing_ok=True)


def save_json(data, file_path: str | Path) -> None:
    """Atomically save JSON data to disk."""

    with _atomic_writer(file_path, "w") as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )


def load_json(file_path: str | Path):
    """Load JSON data from disk."""

    with open(file_path, "r", encoding="utf-8") as file:

        return json.load(file)


def save_image(
    image_bytes: bytes,
    file_path: str | Path
) -> str:
    """Atomically save image bytes to disk."""

    path = Path(file_path)

    with _atomic_writer(path, "wb") as file:

        file.write(image_bytes)

    return str(path)


def is_valid_png(file_path: str | Path) -> bool:
    """Check whether a cached PNG is readable and intact."""

    try:

        with Image.open(file_path) as image:

            if image.format != "PNG":
                return False

            image.verify()

        with Image.open(file_path) as image:

            image.load()

        return True

    except (
        OSError,
        ValueError,
        Image.DecompressionBombError
    ):

        return False



STORAGE_LOCK_FILENAME = ".booktures-operation.lock"


class StorageBusyError(RuntimeError):
    """Another exclusive storage operation is active."""


@contextmanager
def storage_operation(storage_root: str | Path):
    """Prevent overlapping processing and deletion operations.

    Uses an operating-system file lock on Windows and Linux.
    The lock is automatically released if the process exits.
    """

    root = Path(storage_root).resolve()

    root.mkdir(
        parents=True,
        exist_ok=True,
    )

    lock_path = root / STORAGE_LOCK_FILENAME

    if (
        lock_path.is_symlink()
        or lock_path.is_junction()
        or (
            lock_path.exists()
            and not lock_path.is_file()
        )
    ):

        raise ValueError(
            "Unsafe storage lock path"
        )

    with lock_path.open("a+b") as lock_file:

        # Ensure a byte exists for Windows byte-range locking.
        lock_file.seek(0, os.SEEK_END)

        if lock_file.tell() == 0:

            lock_file.write(b"\0")
            lock_file.flush()

        lock_file.seek(0)

        try:

            if os.name == "nt":

                import msvcrt

                msvcrt.locking(
                    lock_file.fileno(),
                    msvcrt.LK_NBLCK,
                    1,
                )

            else:

                import fcntl

                fcntl.flock(
                    lock_file.fileno(),
                    fcntl.LOCK_EX | fcntl.LOCK_NB,
                )

        except OSError as error:

            if error.errno not in {
                errno.EACCES,
                errno.EAGAIN,
                errno.EDEADLK,
            }:

                raise

            raise StorageBusyError(
                "Another storage operation is in progress"
            ) from error

        try:

            yield

        finally:

            lock_file.seek(0)

            if os.name == "nt":

                msvcrt.locking(
                    lock_file.fileno(),
                    msvcrt.LK_UNLCK,
                    1,
                )

            else:

                fcntl.flock(
                    lock_file.fileno(),
                    fcntl.LOCK_UN,
                )
