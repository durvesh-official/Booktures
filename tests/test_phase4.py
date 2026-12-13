
import pytest

from pydantic import ValidationError

from src.schemas import Scene
from src.scene_analyzer import analyze_scene
from src.prompt_builder import build_prompt
from src.llm_client import generate_text, generate_json


# ==========================================
# Reusable test data
# ==========================================

@pytest.fixture
def sample_scene():
    return {
        "characters": [
            {
                "name": "Ethan",
                "appearance": "Brown cloak"
            }
        ],
        "location": "Dark forest",
        "objects": ["Wooden staff"],
        "actions": ["Walking"],
        "atmosphere": "Foggy",
        "visual_focus": "Ethan entering the forest"
    }


# ==========================================
# Pydantic schema tests
# ==========================================

def test_valid_scene(sample_scene):

    scene = Scene.model_validate(sample_scene)

    assert scene.location == "Dark forest"
    assert scene.characters[0].name == "Ethan"


def test_missing_field(sample_scene):

    del sample_scene["location"]

    with pytest.raises(ValidationError):
        Scene.model_validate(sample_scene)


def test_invalid_type(sample_scene):

    sample_scene["objects"] = "Wooden staff"

    with pytest.raises(ValidationError):
        Scene.model_validate(sample_scene)


def test_extra_field(sample_scene):

    sample_scene["unknown"] = "Invalid"

    with pytest.raises(ValidationError):
        Scene.model_validate(sample_scene)


def test_nested_extra_field(sample_scene):

    sample_scene["characters"][0]["unknown"] = "Invalid"

    with pytest.raises(ValidationError):
        Scene.model_validate(sample_scene)


# ==========================================
# Scene Analyzer tests
# ==========================================

def test_scene_analysis(monkeypatch, sample_scene):

    def fake_generate_json(prompt, schema):

        assert "Ethan entered the forest" in prompt
        assert "Brown cloak" in prompt

        assert schema == Scene.model_json_schema()

        return sample_scene

    monkeypatch.setattr(
        "src.scene_analyzer.generate_json",
        fake_generate_json
    )

    scene = analyze_scene(
        "Ethan entered the forest",
        context="Ethan wears a Brown cloak"
    )

    assert isinstance(scene, Scene)
    assert scene.characters[0].name == "Ethan"


@pytest.mark.parametrize("text", ["", "   "])
def test_empty_narrative(text):

    with pytest.raises(ValueError):
        analyze_scene(text)


def test_invalid_scene_response(monkeypatch):

    monkeypatch.setattr(
        "src.scene_analyzer.generate_json",
        lambda prompt, schema: {}
    )

    with pytest.raises(ValidationError):
        analyze_scene("Ethan entered the forest")


# ==========================================
# Prompt Builder tests
# ==========================================

def test_prompt_generation(sample_scene):

    scene = Scene.model_validate(sample_scene)

    prompt = build_prompt(scene)

    assert "Ethan" in prompt
    assert "Brown cloak" in prompt
    assert "Dark forest" in prompt
    assert "Wooden staff" in prompt
    assert "Foggy" in prompt


def test_prompt_with_context(sample_scene):

    scene = Scene.model_validate(sample_scene)

    prompt = build_prompt(
        scene,
        context="Maintain Ethan's brown cloak"
    )

    assert "Maintain Ethan's brown cloak" in prompt


def test_prompt_without_characters(sample_scene):

    sample_scene["characters"] = []

    scene = Scene.model_validate(sample_scene)

    prompt = build_prompt(scene)

    assert "Dark forest" in prompt
    assert "Characters:" not in prompt


def test_unknown_appearance(sample_scene):

    sample_scene["characters"][0]["appearance"] = "none"

    scene = Scene.model_validate(sample_scene)

    prompt = build_prompt(scene)

    assert "Ethan" in prompt
    assert "(none)" not in prompt


def test_empty_scene():

    scene = Scene(
        characters=[],
        location="",
        objects=[],
        actions=[],
        atmosphere="",
        visual_focus=""
    )

    with pytest.raises(ValueError):
        build_prompt(scene)


def test_deterministic_prompt(sample_scene):

    scene = Scene.model_validate(sample_scene)

    assert build_prompt(scene) == build_prompt(scene)


# ==========================================
# LLM Client tests
# ==========================================

def test_generate_text(monkeypatch):

    monkeypatch.setattr(
        "src.llm_client._generate",
        lambda prompt: "Example response"
    )

    assert generate_text("Hello") == "Example response"


def test_generate_json(monkeypatch):

    def fake_generate(prompt, response_format):

        assert response_format["type"] == "json_schema"
        assert response_format["json_schema"]["strict"] is True

        return '{"name": "Ethan"}'

    monkeypatch.setattr(
        "src.llm_client._generate",
        fake_generate
    )

    assert generate_json(
        "Analyze",
        Scene.model_json_schema()
    ) == {"name": "Ethan"}


def test_groq_logs_usage_without_logging_narrative(monkeypatch, caplog):
    import logging
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    client = MagicMock()
    create = client.__enter__.return_value.chat.completions.create
    create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(
            finish_reason="stop",
            message=SimpleNamespace(content='{"name": "A private character"}'),
        )],
        usage=SimpleNamespace(
            prompt_tokens=120, completion_tokens=90, queue_time=0.2,
            prompt_time=0.4, completion_time=1.5,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=70),
        ),
    )
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    monkeypatch.setattr("src.llm_client.Groq", lambda **kwargs: client)

    with caplog.at_level(logging.INFO, logger="src.llm_client"):
        assert generate_json("Private narrative", {}) == {"name": "A private character"}

    assert "prompt_tokens=120 completion_tokens=90 reasoning_tokens=70" in caplog.text
    assert "reasoning_effort=provider_default" in caplog.text
    assert "reasoning_effort" not in create.call_args.kwargs
    assert "test-key" not in caplog.text
    assert "Private narrative" not in caplog.text
    assert "A private character" not in caplog.text


@pytest.mark.parametrize(
    "response",
    ["Invalid JSON", '["Ethan"]']
)
def test_invalid_json_response(monkeypatch, response):

    monkeypatch.setattr(
        "src.llm_client._generate",
        lambda prompt, response_format: response
    )

    with pytest.raises(RuntimeError):
        generate_json("Analyze", {})


@pytest.mark.parametrize("prompt", ["", "   "])
def test_empty_prompt(prompt):

    with pytest.raises(ValueError):
        generate_text(prompt)


def test_missing_api_key(monkeypatch):

    monkeypatch.setattr(
        "src.llm_client.load_dotenv",
        lambda: None
    )

    monkeypatch.delenv(
        "GROQ_API_KEY",
        raising=False
    )

    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        generate_text("Hello")


def test_missing_model(monkeypatch):

    monkeypatch.setattr(
        "src.llm_client.load_dotenv",
        lambda: None
    )

    monkeypatch.setenv(
        "GROQ_API_KEY",
        "fake-test-key"
    )

    monkeypatch.delenv(
        "GROQ_MODEL",
        raising=False
    )

    with pytest.raises(ValueError, match="GROQ_MODEL"):
        generate_text("Hello")
