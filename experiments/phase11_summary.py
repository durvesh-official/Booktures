"""Summarize a Phase 11 run and prepare anonymized visual review assets."""
import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from shutil import copy2
from statistics import mean

from PIL import Image, ImageDraw, ImageFont

from experiments.phase11_evaluate import DATASET


def summarize(root):
    operations_path = root / "operations.json"
    operations = json.loads(operations_path.read_text(encoding="utf-8")) if operations_path.exists() else {}
    if operations.get("mode") != "live":
        raise ValueError("Summarize only a finalized live artifact directory, including partial runs")
    dataset = json.loads(DATASET.read_text(encoding="utf-8-sig"))
    grouped = defaultdict(list)
    visuals = []
    total_pages = sum(len(book["pages"]) for book in dataset["books"])
    for book in dataset["books"]:
        for variant in ("page_only", "contextual"):
            folder = root / book["id"] / variant
            for index, annotation in enumerate(book["pages"], 1):
                path = folder / f"page_{index:03d}.json"
                if not path.exists():
                    continue
                row = json.loads(path.read_text(encoding="utf-8"))
                grouped[variant].append(row)
                for kind in ("unconditioned", "conditioned"):
                    visual = folder / f"page_{index:03d}_{kind}.png"
                    if visual.exists():
                        visuals.append((book["id"], index, variant, kind, visual, annotation["criteria"]))
    summary = {"expected_pages_per_analysis_variant": total_pages, "operations": operations["requests"], "variants": {}}
    def timings(values):
        return {"count": len(values), "mean": mean(values), "minimum": min(values), "maximum": max(values)} if values else None

    for variant, rows in grouped.items():
        tp = sum(row["expected_eligibility"] and row["actual_eligibility"] for row in rows)
        tn = sum(not row["expected_eligibility"] and not row["actual_eligibility"] for row in rows)
        fp = sum(not row["expected_eligibility"] and row["actual_eligibility"] for row in rows)
        fn = sum(row["expected_eligibility"] and not row["actual_eligibility"] for row in rows)
        summary["variants"][variant] = {
            "evaluated": len(rows), "eligibility": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
            "eligibility_accuracy": (tp + tn) / len(rows),
            "analysis_seconds_including_pacing": timings([r["analysis_seconds"] for r in rows]),
            "unconditioned_seconds": timings([r["unconditioned_seconds"] for r in rows if "unconditioned_seconds" in r]),
            "conditioned_seconds_including_portrait": timings([r["conditioned_seconds_including_portrait"] for r in rows if "conditioned_seconds_including_portrait" in r]),
            "scene_count": sum(r["actual_eligibility"] for r in rows),
            "unconditioned_images": sum("unconditioned_seconds" in r for r in rows),
            "conditioned_images": sum("conditioned_seconds_including_portrait" in r for r in rows),
        }
    metrics = operations.get("groq_metrics", [])
    usage = [row for row in metrics if row.get("prompt_tokens") is not None and row.get("completion_tokens") is not None]
    prompt_tokens = sum(row["prompt_tokens"] for row in usage)
    completion_tokens = sum(row["completion_tokens"] for row in usage)
    summary["groq"] = {
        "reported_usage_calls": len(usage), "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
        "sdk_wall_seconds_including_experiment_pacing": timings([row["wall_s"] for row in usage]),
        "provider_total_seconds": timings([row["provider_total_s"] for row in usage if row.get("provider_total_s") is not None]),
        "estimated_metered_usd": (prompt_tokens * 0.17 + completion_tokens * 0.36) / 1_000_000,
    }
    summary["visual_count"] = len(visuals)
    summary["cloudflare_output_tile_neurons_estimate"] = operations["requests"]["cloudflare"] * 4 * 26.05
    reference_tiles = sum(len(r.get("references", [])) for rows in grouped.values() for r in rows)
    summary["cloudflare_reference_tile_neurons_estimate"] = reference_tiles * 5.37
    summary["cloudflare_estimated_metered_usd"] = (summary["cloudflare_output_tile_neurons_estimate"] + summary["cloudflare_reference_tile_neurons_estimate"]) * 0.011 / 1000
    summary["cloudflare_note"] = "Estimate assumes attempted requests are billed for 1024x1024 outputs and each resized reference consumes one 512x512 tile. Actual billing unknown."
    (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    bars = []
    for variant, stats in summary["variants"].items():
        for key, label in (("unconditioned_seconds", "plain image"), ("conditioned_seconds_including_portrait", "conditioned incl. portrait")):
            if stats.get(key):
                bars.append((f"{variant} / {label}", stats[key]))
    if bars:
        canvas = Image.new("RGB", (1100, 120 + 92 * len(bars)), "#faf8f3")
        draw = ImageDraw.Draw(canvas)
        heading = ImageFont.load_default(size=24)
        font = ImageFont.load_default(size=18)
        draw.text((34, 22), "Image-generation stage latency", fill="#222222", font=heading)
        draw.text((34, 56), "Mean and observed range (seconds); includes local image preparation and storage.", fill="#444444", font=font)
        maximum = max(item["maximum"] for _, item in bars)
        for index, (label, item) in enumerate(bars):
            y = 105 + 92 * index
            draw.text((34, y), label, fill="#222222", font=font)
            length = int(620 * item["mean"] / maximum)
            draw.rectangle((34, y + 30, 34 + length, y + 50), fill="#95744f")
            draw.text((690, y + 28), f"{item['mean']:.2f} s  [{item['minimum']:.2f}–{item['maximum']:.2f}], n={item['count']}", fill="#222222", font=font)
        canvas.save(root / "stage_latency.png")
    review = root / "visual_review"
    review.mkdir(exist_ok=False)
    random.Random(11).shuffle(visuals)
    with (review / "key.csv").open("w", newline="", encoding="utf-8") as key_file, (review / "ratings.csv").open(
        "w", newline="", encoding="utf-8"
    ) as rating_file:
        key = csv.writer(key_file)
        rating = csv.writer(rating_file)
        key.writerow(["id", "book", "page", "variant", "conditioning", "source"])
        rating.writerow(["id", "book", "page", "criteria", "alignment_0_2", "character_0_2", "objects_0_2",
                         "location_0_2", "art_quality_0_2", "notes"])
        width = 350
        sheet = Image.new("RGB", (width * 3, 380 * max(1, (len(visuals) + 2) // 3)), "white")
        draw = ImageDraw.Draw(sheet)
        for index, (book, page, variant, kind, visual, criteria) in enumerate(visuals):
            identifier = f"V{index + 1:03d}"
            copy2(visual, review / f"{identifier}.png")
            key.writerow([identifier, book, page, variant, kind, str(visual.relative_to(root))])
            rating.writerow([identifier, book, page, " | ".join(criteria), "", "", "", "", "", ""])
            with Image.open(visual) as source:
                source.thumbnail((320, 320))
                x, y = (index % 3) * width + 15, (index // 3) * 380 + 10
                sheet.paste(source.convert("RGB"), (x, y))
                draw.text((x, y + 325), f"{identifier} | {book} p{page}", fill="black")
        sheet.save(review / "contact_sheet.png")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    summarize(parser.parse_args().root)
