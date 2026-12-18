"""Materialize the original annotated stories into digitally generated PDF demo books."""
import argparse
import json
from pathlib import Path

import pymupdf

from experiments.phase11_evaluate import DATASET


def create_pdfs(output: Path):
    output.mkdir(parents=True, exist_ok=False)
    source = json.loads(DATASET.read_text(encoding="utf-8-sig"))
    for story in source["books"]:
        destination = output / f"{story['id']}.pdf"
        with pymupdf.open() as document:
            for record in story["pages"]:
                page = document.new_page(width=595, height=842)
                remaining = page.insert_textbox(
                    pymupdf.Rect(72, 72, 523, 770), record["text"], fontsize=14,
                    fontname="helv", lineheight=1.35,
                )
                if remaining < 0:
                    raise ValueError("Story page exceeds the demo PDF layout")
            document.save(destination)
        with pymupdf.open(destination) as document:
            actual = [" ".join(page.get_text().split()) for page in document]
            expected = [" ".join(record["text"].split()) for record in story["pages"]]
            if actual != expected:
                raise ValueError(f"PDF text did not round-trip for {story['id']}")
        print(f"{destination}: {len(actual)} verified pages")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    create_pdfs(parser.parse_args().output)
