import json
from pathlib import Path

def save_json(data, file_path):
    path = Path(file_path)
    
    path.parent.mkdir(
        parents = True,
        exist_ok= True
    )
    
    with open(path, "w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )
        
        
def load_json(file_path):
    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def save_image(
    image_bytes: bytes,
    file_path: str | Path
) -> str:
    """Save generated image bytes to disk."""

    path = Path(file_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    path.write_bytes(image_bytes)

    return str(path)