from pathlib import Path

from src.storage_manager import load_json, save_image
from src.image_generator import generate_image


def generate_illustrations(
    scenes_path: str | Path,
    output_dir: str | Path
) -> list[str]:
    """Generate and save illustrations for all scenes."""

    scenes = load_json(scenes_path)

    output_dir = Path(output_dir)

    image_paths = []

    for record in scenes:

        page_number = record["page_number"]
        prompt = record["prompt"]

        print(f"Generating illustration for page {page_number}...")

        image_bytes = generate_image(prompt)

        file_path = output_dir / f"page_{page_number:03d}.png"

        saved_path = save_image(image_bytes, file_path)

        image_paths.append(saved_path)

        print(f"Saved: {saved_path}")

    return image_paths
