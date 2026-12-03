import re


def clean_text(raw_text):
    paragraphs = re.split(
        r"\n\s*\n", raw_text.strip()
    )

    cleaned_paragraphs = []

    for paragraph in paragraphs:
        paragraph = re.sub(r"\s+", " ", paragraph)
        cleaned_paragraphs.append(paragraph.strip())

    return "\n\n".join(cleaned_paragraphs)


if __name__ == "__main__":
    raw_text = "  Ethan    entered\n the forest.\n\nHe carried\t a staff.  "

    print(clean_text(raw_text))