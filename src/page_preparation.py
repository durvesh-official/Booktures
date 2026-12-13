import re

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.pdf_processor import (
    validate_pdf,
    extract_pages,
    render_pages
)

from src.storage_manager import (
    get_book_id,
    get_book_directory,
    save_json,
    load_json
)


PAGE_CACHE_VERSION = 1


@dataclass(frozen=True, slots=True)
class PreparedPage:
    """A prepared PDF page ready for narrative processing."""

    page_number: int
    text: str
    original_page_path: str
    skip_reason: str | None = None

    @property
    def should_analyze(self) -> bool:

        return self.skip_reason is None


@dataclass(frozen=True, slots=True)
class PreparedBook:
    """A validated book and its prepared pages."""

    book_id: str
    book_dir: Path
    pages: tuple[PreparedPage, ...]

    @property
    def total_pages(self) -> int:

        return len(self.pages)


class _ExtractedPage(BaseModel):
    """Validated cached PDF text record."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    page_number: int = Field(ge=1)
    raw_text: str
    cleaned_text: str


class _PageCache(BaseModel):
    """Versioned PDF extraction and rendering metadata."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    version: Literal[1] = PAGE_CACHE_VERSION

    book_id: str = Field(
        pattern=r"^[0-9a-f]{64}$"
    )

    render_dpi: int = Field(gt=0)

    pages: list[_ExtractedPage]


def get_skip_reason(raw_text: str) -> str | None:
    """Identify clearly non-narrative pages conservatively."""

    lines = [
        line.strip()
        for line in raw_text.splitlines()
        if line.strip()
    ]

    if not lines:

        return "No extractable text"

    text = " ".join(lines)

    # Only skip standalone structural headings.
    heading_pattern = (
        r"(?:chapter|part|book)\s+"
        r"(?:\d+|[ivxlcdm]+|"
        r"one|two|three|four|five|six|"
        r"seven|eight|nine|ten)"
        r"[.:]?"
    )

    if re.fullmatch(
        heading_pattern,
        text,
        flags=re.IGNORECASE
    ):

        return "Standalone chapter or section heading"

    if text.casefold() in {
        "prologue",
        "epilogue"
    }:

        return "Standalone chapter or section heading"

    # Require recognizable table-of-contents entries.
    if (
        lines[0].casefold() in {
            "contents",
            "table of contents"
        }
        and len(lines) >= 3
    ):

        entries = lines[1:]

        if all(
            re.fullmatch(
                r".+\.{2,}\s*\d+",
                entry
            )
            for entry in entries
        ):

            return "Table of contents"

    # Only skip clearly identifiable copyright notices.
    copyright_pattern = (
        r"(?:copyright(?:\s*(?:©|\(c\)))?"
        r"|©|\(c\))\s*\d{4}\b.*"
    )

    if (
        len(lines) >= 2
        and re.fullmatch(
            copyright_pattern,
            lines[0],
            flags=re.IGNORECASE
        )
    ):

        rights_pattern = r"all rights reserved\.?"

        allowed_pattern = (
            r"(?:all rights reserved\.?"
            r"|isbn(?:-10|-13)?\s*:?\s*[\dXx -]+)"
        )

        has_rights_notice = any(
            re.fullmatch(
                rights_pattern,
                line,
                flags=re.IGNORECASE
            )
            for line in lines[1:]
        )

        if has_rights_notice and all(
            re.fullmatch(
                allowed_pattern,
                line,
                flags=re.IGNORECASE
            )
            for line in lines[1:]
        ):

            return "Copyright notice"

    # Uncertain pages must reach narrative analysis.
    return None


def _validate_cache(
    cache: _PageCache,
    book_id: str,
    page_count: int,
    render_dpi: int
) -> None:
    """Ensure cached pages match the current book configuration."""

    if (
        cache.book_id != book_id
        or cache.render_dpi != render_dpi
    ):

        raise ValueError(
            "Page cache configuration mismatch"
        )

    if len(cache.pages) != page_count:

        raise ValueError(
            "Cached page count does not match PDF"
        )

    for expected, page in enumerate(
        cache.pages,
        start=1
    ):

        if page.page_number != expected:

            raise ValueError(
                "Cached pages must be sequential"
            )


def prepare_pages(
    pdf_path: str | Path,
    storage_root: str | Path = "storage/books",
    *,
    render_dpi: int = 150
) -> PreparedBook:
    """Validate, extract, render and prepare all PDF pages."""

    if type(render_dpi) is not int or render_dpi <= 0:

        raise ValueError("Invalid rendering DPI")

    page_count = validate_pdf(pdf_path)

    book_id = get_book_id(pdf_path)

    book_dir = get_book_directory(
        storage_root,
        book_id
    )

    pages_dir = book_dir / "pages"

    cache_path = book_dir / "pages.json"

    if cache_path.exists():

        try:

            cache = _PageCache.model_validate(
                load_json(cache_path)
            )

        except ValueError as error:

            raise ValueError(
                "Invalid page cache"
            ) from error

        _validate_cache(
            cache,
            book_id,
            page_count,
            render_dpi
        )

    else:

        # Existing images without cache metadata have
        # unknown rendering settings and provenance.
        if any(pages_dir.glob("page_*.png")):

            raise ValueError(
                "Page cache is missing while "
                "rendered pages exist"
            )

        extracted = extract_pages(pdf_path)

        cache = _PageCache(
            book_id=book_id,
            render_dpi=render_dpi,
            pages=[
                _ExtractedPage.model_validate(page)
                for page in extracted
            ]
        )

        _validate_cache(
            cache,
            book_id,
            page_count,
            render_dpi
        )

        # Persist extraction metadata before rendering.
        save_json(
            cache.model_dump(mode="json"),
            cache_path
        )

    image_paths = render_pages(
        pdf_path,
        pages_dir,
        dpi=render_dpi,
        reuse_existing=True
    )

    if len(image_paths) != page_count:

        raise RuntimeError(
            "Rendered page count does not match PDF"
        )

    prepared_pages = tuple(
        PreparedPage(
            page_number=page.page_number,
            text=page.cleaned_text,
            original_page_path=image_path,
            skip_reason=get_skip_reason(
                page.raw_text
            )
        )
        for page, image_path in zip(
            cache.pages,
            image_paths,
            strict=True
        )
    )

    return PreparedBook(
        book_id=book_id,
        book_dir=book_dir,
        pages=prepared_pages
    )
