import pymupdf
from pathlib import Path
from src.text_cleaner import clean_text
from src.storage_manager import save_json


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



def render_pages(pdf_path, output_dir, dpi=150):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    image_paths = []
    
    with pymupdf.open(pdf_path) as document:
        
        for i in range(len(document)):
            page = document[i]
            
            pixmap = page.get_pixmap(dpi=dpi)
            
            filename = f"page_{i + 1:03d}.png"
            image_path = output_dir / filename
            
            pixmap.save(str(image_path))
            
            image_paths.append(str(image_path))
            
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
