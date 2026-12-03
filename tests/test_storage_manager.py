from src.storage_manager import save_json, load_json


def test_create_json_file(tmp_path):
    path = tmp_path / "test.json"

    save_json({"name": "Ethan"}, path)

    assert path.is_file()


def test_create_parent_directories(tmp_path):
    path = tmp_path / "book" / "data" / "pages.json"

    save_json([], path)

    assert path.is_file()


def test_save_and_load(tmp_path):
    path = tmp_path / "test.json"

    data = [
        {
            "page_number": 1,
            "cleaned_text": "Ethan entered the forest."
        }
    ]

    save_json(data, path)

    assert load_json(path) == data


def test_unicode_preservation(tmp_path):
    path = tmp_path / "test.json"

    data = {"text": "नमस्ते — Booktures"}

    save_json(data, path)

    assert load_json(path) == data
    assert "नमस्ते" in path.read_text(encoding="utf-8")


def test_empty_data(tmp_path):
    path = tmp_path / "test.json"

    save_json([], path)

    assert load_json(path) == []