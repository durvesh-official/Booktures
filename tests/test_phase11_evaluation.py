import json
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from experiments.phase11_evaluate import evaluate
from experiments.phase11_summary import summarize
from src.schemas import GroundedScene, MemoryUpdate, PageAnalysis


def test_phase11_runner_isolates_context_and_variants(tmp_path):
    image = BytesIO()
    Image.new("RGB", (32, 32), "white").save(image, format="PNG")
    calls = []

    def fake_analyze(text, context):
        calls.append((text, context))
        return PageAnalysis(
            scene=GroundedScene(characters=[], location="test", objects=[], actions=[],
                                atmosphere="", visual_focus=text, selected_excerpt=text),
            frame_time="main_timeline",
            memory_update=MemoryUpdate(summary=text, characters=[], locations=[], objects=[]),
            skip_reason=None,
        )

    output = tmp_path / "run"
    with patch("experiments.phase11_evaluate.analyze_page", side_effect=fake_analyze), patch(
        "experiments.phase11_evaluate.validate_page_evidence"
    ), patch("src.image_generator.generate_image", return_value=image.getvalue()):
        evaluate(output, live=True, groq_limit=32, cloudflare_limit=28)
    assert len(calls) == 16
    for start in (0, 8):
        assert all(context == "{}" for _, context in calls[start:start + 4])
        for index in range(start + 4, start + 8):
            _, context = calls[index]
            assert all(text not in context for text, _ in calls[index:start + 8])
    assert len(list(output.rglob("*_conditioned.png"))) == 8
    assert len(list(output.rglob("*_unconditioned.png"))) == 16
    assert json.loads((output / "operations.json").read_text())["requests"] == {"groq": 0, "cloudflare": 0}

    summarize(output)
    summary = json.loads((output / "summary.json").read_text())
    assert summary["variants"]["page_only"]["evaluated"] == 8
    assert summary["visual_count"] == 24
    assert (output / "visual_review" / "contact_sheet.png").is_file()
