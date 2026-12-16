import pymupdf
from pathlib import Path
from src.text_cleaner import clean_text
from src.storage_manager import (
    save_json,
    save_image,
    is_valid_png
)



def validate_pdf_document(
    document: pymupdf.Document,
) -> int:
    """Validate an opened PDF document and return its page count."""

    if not document.is_pdf:
        raise ValueError(
            "Input file is not a PDF"
        )

    if document.needs_pass:
        raise ValueError(
            "Password-protected PDFs are not supported"
        )

    page_count = len(document)

    if page_count == 0:
        raise ValueError(
            "PDF contains no pages"
        )

    return page_count


def validate_pdf(pdf_path: str | Path) -> int:
    """Validate a readable PDF and return its page count."""

    path = Path(pdf_path)

    if not path.exists():
        raise FileNotFoundError(
            f"PDF file not found: {path}"
        )

    if not path.is_file():
        raise ValueError(
            f"Expected a PDF file, not a directory: {path}"
        )

    try:
        document = pymupdf.open(path)

    except (RuntimeError, ValueError) as error:
        raise ValueError(
            f"Unable to open PDF: {path.name}"
        ) from error

    with document:

        return validate_pdf_document(document)



def extract_pages(pdf_path):
    pages = []
    
    with pymupdf.open(pdf_path) as document:
        
        for i in range(len(document)):
            page = document[i]
            
            raw_text = page.get_text(sort=True)
            cleaned_text = clean_text(raw_text)
            
            pages.append({
                "page_number": i + 1,
                "raw_text": raw_text,
                "cleaned_text": cleaned_text
            })
        
    return pages




def render_pages(
    pdf_path,
    output_dir,
    dpi=150,
    *,
    reuse_existing=False
):
    """Render original PDF pages with optional cached image reuse."""

    output_dir = Path(output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    image_paths = []

    with pymupdf.open(pdf_path) as document:

        for i in range(len(document)):

            filename = f"page_{i + 1:03d}.png"

            image_path = output_dir / filename

            if (
                reuse_existing
                and is_valid_png(image_path)
            ):

                image_paths.append(str(image_path))

                continue

            page = document[i]

            pixmap = page.get_pixmap(dpi=dpi)

            image_bytes = pixmap.tobytes("png")

            saved_path = save_image(
                image_bytes,
                image_path
            )

            image_paths.append(saved_path)

    return image_paths


if __name__ == "__main__":
    pdf_path = "samples/booktures_sample.pdf"

    pages = extract_pages(pdf_path)

    save_json(
        pages,
        "storage/booktures_sample/pages.json"
    )

    image_paths = render_pages(
        pdf_path,
        "storage/booktures_sample/pages"
    )

    print("JSON file saved successfully!")
    print(f"{len(image_paths)} pages rendered successfully!")
