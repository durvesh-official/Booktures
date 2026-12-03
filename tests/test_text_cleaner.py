from src.text_cleaner import clean_text


def test_strip_whitespace():
    assert clean_text("  Hello  ") == "Hello"


def test_multiple_spaces():
    assert clean_text("Hello    World") == "Hello World"


def test_single_newline():
    assert clean_text("Hello\nWorld") == "Hello World"


def test_preserve_paragraphs():
    assert clean_text("Hello\n\nWorld") == "Hello\n\nWorld"


def test_tabs():
    assert clean_text("Hello\tWorld") == "Hello World"


def test_empty_string():
    assert clean_text("") == ""


def test_whitespace_only():
    assert clean_text("   \n\t  ") == ""


def test_preserve_hyphens():
    assert clean_text("shoulder-length hair") == "shoulder-length hair"