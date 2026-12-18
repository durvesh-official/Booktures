"""Publish measured aggregate results and a labelled comparison from a rated Phase 11 run."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from shutil import copy2

from PIL import Image, ImageDraw, ImageFont


def publish(root: Path, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    visual_review = root / "visual_review"
    with (visual_review / "key.csv").open(newline="", encoding="utf-8") as file:
        key = list(csv.DictReader(file))
    with (visual_review / "ratings.csv").open(newline="", encoding="utf-8") as file:
        ratings = {row["id"]: row for row in csv.DictReader(file)}
    fields = ("alignment_0_2", "character_0_2", "objects_0_2", "location_0_2", "art_quality_0_2")
    groups = defaultdict(list)
    images = {}
    for item in key:
        label = (item["variant"], item["conditioning"])
        groups[label].append(ratings[item["id"]])
        images[(item["book"], int(item["page"]), *label)] = visual_review / f"{item['id']}.png"
    summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
    summary["subjective_visual_review"] = {
        "review_type": "Single AI-assisted reviewer scored anonymized images before variant key was revealed.",
        "scale": "0 absent/contradicted, 1 partial, 2 present, equal weights",
        "variants": {
            "/".join(label): {"n": len(rows), "max_per_category": 2 * len(rows),
                             "category_totals": {field: sum(int(row[field]) for row in rows) for field in fields}}
            for label, rows in groups.items()
        },
    }
    narrative = root / "narrative_ratings.csv"
    if narrative.exists():
        with narrative.open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        summary["subjective_narrative_review"] = {
            "review_type": "Single AI-assisted source-annotation assessment",
            "criteria": len(rows),
            "page_only_pass": sum(int(row["page_only_pass"]) for row in rows),
            "contextual_pass": sum(int(row["contextual_pass"]) for row in rows),
        }
        copy2(narrative, output / "phase11_narrative_ratings.csv")
    (output / "phase11_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    copy2(visual_review / "ratings.csv", output / "phase11_visual_ratings.csv")
    copy2(visual_review / "key.csv", output / "phase11_visual_key.csv")
    if (root / "stage_latency.png").exists():
        copy2(root / "stage_latency.png", output / "phase11_stage_latency.png")
    columns = (
        ("page_only", "unconditioned", "Page-only"),
        ("contextual", "unconditioned", "Context / no portrait"),
        ("contextual", "conditioned", "Context / portrait"),
    )
    pages = sorted({(book, page) for book, page, _, _ in images})
    canvas = Image.new("RGB", (1070, 75 + 365 * len(pages)), "#faf8f3")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=18)
    heading = ImageFont.load_default(size=27)
    draw.text((15, 10), "Phase 11 actual paired image outputs", fill="#222222", font=heading)
    for column, (_, _, label) in enumerate(columns):
        draw.text((15 + column * 350, 50), label, fill="#222222", font=font)
    for row_index, (book, page) in enumerate(pages):
        y = 85 + row_index * 365
        draw.text((15, y), f"{book.replace('_', ' ').title()} · page {page}", fill="#222222", font=font)
        for column, (variant, conditioning, _) in enumerate(columns):
            source = images.get((book, page, variant, conditioning))
            if source is None:
                continue
            with Image.open(source) as image:
                image.thumbnail((320, 320))
                canvas.paste(image.convert("RGB"), (15 + 350 * column, y + 30))
    canvas.save(output / "phase11_visual_comparison.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    publish(args.root, args.output)
