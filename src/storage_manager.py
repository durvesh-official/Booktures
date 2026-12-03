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

