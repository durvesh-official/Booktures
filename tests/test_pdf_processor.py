from pathlib import Path

import pymupdf

from src.pdf_processor import extract_pages, render_pages


PDF_PATH = Path("samples/booktures_sample.pdf")


def test_page_count():
    pages = extract_pages(PDF_PATH)
    assert len(pages) == 5


def test_page_numbering():
    pages = extract_pages(PDF_PATH)

    numbers = [page["page_number"] for page in pages]

    assert numbers == [1, 2, 3, 4, 5]


def test_page_structure():
    pages = extract_pages(PDF_PATH)

    for page in pages:
        assert "page_number" in page
        assert "raw_text" in page
        assert "cleaned_text" in page


def test_non_empty_text():
    pages = extract_pages(PDF_PATH)

    for page in pages:
        assert page["raw_text"].strip()
        assert page["cleaned_text"].strip()


def test_narrative_content():
    pages = extract_pages(PDF_PATH)

    assert "Ethan" in pages[0]["cleaned_text"]
    assert "blue crystal" in pages[2]["cleaned_text"]
    assert "Mira" in pages[3]["cleaned_text"]


def test_render_page_count(tmp_path):
    images = render_pages(PDF_PATH, tmp_path)

    assert len(images) == 5


def test_render_filenames(tmp_path):
    images = render_pages(PDF_PATH, tmp_path)

    for i, image in enumerate(images, start=1):
        assert Path(image).name == f"page_{i:03d}.png"


def test_render_valid_images(tmp_path):
    images = render_pages(PDF_PATH, tmp_path)

    for image in images:
        path = Path(image)

        assert path.is_file()
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

        pixmap = pymupdf.Pixmap(str(path))

        assert pixmap.width > 0
        assert pixmap.height > 0