import json
import httpx
from io import BytesIO
from PIL import Image

from groq import BadRequestError
from pydantic import ValidationError
import pytest

from src.schemas import ContextualScene
from src.scene_analyzer import analyze_contextual_scene
from src.llm_client import generate_json

from src.art_style import ArtStyle, DEFAULT_ART_STYLE
from src.prompt_builder import build_contextual_prompt

from src.reference_manager import ReferenceManager
from src.character_references import CharacterReferenceManager


from src.context_manager import ContextManager
from src.schemas import (
    Character,
    LocationMemory,
    ObjectMemory,
    MemoryUpdate
)


# ==========================================
# Reusable test helper
# ==========================================

def make_update(**changes):

    data = {
        "summary": "Narrative summary",
        "characters": [],
        "locations": [],
        "objects": []
    }

    data.update(changes)

    return MemoryUpdate(**data)


# ==========================================
# Context Manager tests
# ==========================================

def test_initial_context():

    manager = ContextManager()

    context = json.loads(manager.get_context(1))

    assert context["through_page"] == 0
    assert context["previous_page"] == ""
    assert context["summary"] == ""
    assert context["characters"] == []
    assert context["locations"] == []
    assert context["objects"] == []


def test_persistent_memory():

    manager = ContextManager()

    update = make_update(
        characters=[
            Character(
                name="Ethan",
                appearance="Brown hair, green cloak"
            )
        ],
        locations=[
            LocationMemory(
                name="Temple",
                description="Ancient stone structure"
            )
        ],
        objects=[
            ObjectMemory(
                name="Staff",
                description="Wooden staff",
                holder="Ethan",
                location="Temple",
                state="Held"
            )
        ]
    )

    manager.advance(1, "Ethan entered the temple.", update)

    manager.advance(
        2,
        "He walked inside.",
        make_update(summary="Ethan explored the temple.")
    )

    context = json.loads(manager.get_context(3))

    assert context["through_page"] == 2
    assert context["previous_page"] == "He walked inside."
    assert context["summary"] == "Ethan explored the temple."

    assert context["characters"][0]["appearance"] == (
        "Brown hair, green cloak"
    )
    assert context["locations"][0]["description"] == (
        "Ancient stone structure"
    )
    assert context["objects"][0]["holder"] == "Ethan"


def test_object_state_change():

    manager = ContextManager()

    staff = ObjectMemory(
        name="Staff",
        description="Wooden staff",
        holder="Ethan",
        location="Temple",
        state="Held"
    )

    manager.advance(
        1,
        "Ethan carried his staff.",
        make_update(objects=[staff])
    )

    updated_staff = ObjectMemory(
        name="STAFF",
        description="Wooden staff",
        holder="",
        location="Beside the pedestal",
        state="Left behind"
    )

    manager.advance(
        2,
        "Ethan left his staff behind.",
        make_update(objects=[updated_staff])
    )

    context = json.loads(manager.get_context(3))

    assert len(context["objects"]) == 1
    assert context["objects"][0]["holder"] == ""
    assert context["objects"][0]["state"] == "Left behind"
    assert context["objects"][0]["location"] == "Beside the pedestal"


def test_character_appearance_change():

    manager = ContextManager()

    manager.advance(
        1,
        "A pilot named Alex wore a blue uniform.",
        make_update(
            characters=[
                Character(
                    name="Alex",
                    appearance="Short black hair, blue uniform"
                )
            ]
        )
    )

    manager.advance(
        2,
        "Alex changed into a spacesuit.",
        make_update(
            characters=[
                Character(
                    name="Alex",
                    appearance="Short black hair, spacesuit"
                )
            ]
        )
    )

    context = json.loads(manager.get_context(3))

    assert len(context["characters"]) == 1
    assert context["characters"][0]["appearance"] == (
        "Short black hair, spacesuit"
    )


def test_page_order_enforcement():

    manager = ContextManager()

    with pytest.raises(ValueError, match="Expected page 1"):
        manager.get_context(5)

    with pytest.raises(ValueError, match="Expected page 1"):
        manager.advance(3, "Future page", make_update())

    manager.advance(1, "First page", make_update())

    with pytest.raises(ValueError, match="Expected page 2"):
        manager.get_context(1)

    with pytest.raises(ValueError, match="Expected page 2"):
        manager.advance(1, "Repeated page", make_update())


def test_book_memory_isolation():

    first_book = ContextManager()
    second_book = ContextManager()

    first_book.advance(
        1,
        "Ethan appeared.",
        make_update(
            characters=[
                Character(
                    name="Ethan",
                    appearance="Green cloak"
                )
            ]
        )
    )

    context = json.loads(second_book.get_context(1))

    assert context["characters"] == []
    assert context["through_page"] == 0


def test_duplicate_update_does_not_modify_memory():

    manager = ContextManager()

    update = make_update(
        characters=[
            Character(
                name="Ethan",
                appearance="Green cloak"
            ),
            Character(
                name="ETHAN",
                appearance="Blue cloak"
            )
        ]
    )

    with pytest.raises(ValueError, match="Duplicate"):
        manager.advance(1, "First page", update)

    context = json.loads(manager.get_context(1))

    assert context["characters"] == []
    assert context["through_page"] == 0


def test_memory_copy_isolation():

    manager = ContextManager()

    update = make_update(
        characters=[
            Character(
                name="Alex",
                appearance="Blue uniform"
            )
        ]
    )

    manager.advance(1, "Alex appeared.", update)

    update.characters[0].appearance = "Red uniform"

    context = json.loads(manager.get_context(2))

    assert context["characters"][0]["appearance"] == (
        "Blue uniform"
    )


def test_long_book_processing():

    manager = ContextManager()

    for page_number in range(1, 301):

        manager.advance(
            page_number,
            f"Narrative page {page_number}",
            make_update(
                summary=f"Story through page {page_number}"
            )
        )

    context = json.loads(manager.get_context(301))

    assert context["through_page"] == 300
    assert context["previous_page"] == "Narrative page 300"
    assert context["summary"] == "Story through page 300"



# ==========================================
# Contextual Scene Analysis tests
# ==========================================

def make_contextual_response():

    return {
        "scene": {
            "characters": [
                {
                    "name": "Alex",
                    "appearance": "Short black hair, blue uniform"
                }
            ],
            "location": "Spaceship",
            "objects": ["Control panel"],
            "actions": ["Operating control panel"],
            "atmosphere": "Tense",
            "visual_focus": "Alex operating the spaceship controls"
        },
        "memory_update": {
            "summary": "Alex entered the spaceship.",
            "characters": [
                {
                    "name": "Alex",
                    "appearance": "Short black hair, blue uniform"
                }
            ],
            "locations": [],
            "objects": []
        }
    }


def test_contextual_scene_analysis(monkeypatch):

    manager = ContextManager()

    pages = [
        "Alex entered the spaceship.",
        "Alex discovered the alien artifact."
    ]

    def fake_generate_json(prompt, schema):

        assert schema == ContextualScene.model_json_schema()

        narrative = json.loads(
            prompt.rsplit("Narrative data:", 1)[1]
        )

        if narrative["current_page"] == pages[0]:

            assert "alien artifact" not in prompt
            assert narrative["previous_context"]["characters"] == []

        else:

            assert narrative["previous_context"]["through_page"] == 1

            assert narrative["previous_context"]["characters"][0]["name"] == (
                "Alex"
            )

        return make_contextual_response()

    monkeypatch.setattr(
        "src.scene_analyzer.generate_json",
        fake_generate_json
    )

    for number, text in enumerate(pages, start=1):

        result = analyze_contextual_scene(
            text,
            manager.get_context(number)
        )

        assert isinstance(result, ContextualScene)

        manager.advance(
            number,
            text,
            result.memory_update
        )


def test_invalid_contextual_response(monkeypatch):

    response = make_contextual_response()

    response["scene"]["objects"] = [
        {"name": "Control panel"}
    ]

    monkeypatch.setattr(
        "src.scene_analyzer.generate_json",
        lambda prompt, schema: response
    )

    with pytest.raises(ValidationError):
        analyze_contextual_scene("Alex entered the spaceship.")


def test_empty_contextual_narrative(monkeypatch):

    def block_request(*args, **kwargs):
        pytest.fail("Unexpected API request")

    monkeypatch.setattr(
        "src.scene_analyzer.generate_json",
        block_request
    )

    with pytest.raises(ValueError):
        analyze_contextual_scene("   ")


# ==========================================
# LLM Retry Mechanism tests
# ==========================================

def make_api_error(code="json_validate_failed"):

    body = {
        "error": {
            "message": "Simulated API error",
            "code": code
        }
    }

    response = httpx.Response(
        400,
        json=body,
        request=httpx.Request(
            "POST",
            "https://example.com"
        )
    )

    return BadRequestError(
        "Simulated API error",
        response=response,
        body=body
    )


def test_schema_retry_success(monkeypatch, caplog):

    attempts = []

    def fake_generate(prompt, response_format):

        attempts.append(prompt)

        if len(attempts) == 1:
            raise make_api_error()

        return '{"status": "success"}'

    monkeypatch.setattr(
        "src.llm_client._generate",
        fake_generate
    )

    result = generate_json("Analyze narrative", {})

    assert result == {"status": "success"}
    assert len(attempts) == 2
    assert "Groq schema validation failed attempt=1 max_attempts=2" in caplog.text


def test_schema_retry_exhausted(monkeypatch):

    attempts = []

    def fake_generate(prompt, response_format):

        attempts.append(prompt)

        raise make_api_error()

    monkeypatch.setattr(
        "src.llm_client._generate",
        fake_generate
    )

    with pytest.raises(
        RuntimeError,
        match="after multiple attempts"
    ):
        generate_json("Analyze narrative", {})

    assert len(attempts) == 2


def test_schema_retry_followed_by_invalid_json_stops(monkeypatch, caplog):
    attempts = []

    def fake_generate(prompt, response_format):
        attempts.append(prompt)
        if len(attempts) == 1:
            raise make_api_error()
        return "invalid JSON"

    monkeypatch.setattr("src.llm_client._generate", fake_generate)
    with pytest.raises(RuntimeError, match="invalid JSON"):
        generate_json("Analyze narrative", {})
    assert len(attempts) == 2
    assert "schema validation failed attempt=1 max_attempts=2" in caplog.text


def test_unrelated_api_error_not_retried(monkeypatch):

    attempts = []

    def fake_generate(prompt, response_format):

        attempts.append(prompt)

        raise make_api_error("invalid_request")

    monkeypatch.setattr(
        "src.llm_client._generate",
        fake_generate
    )

    with pytest.raises(BadRequestError):
        generate_json("Analyze narrative", {})

    assert len(attempts) == 1


# ==========================================
# Artistic configuration tests
# ==========================================

def test_default_art_style():

    prompt = DEFAULT_ART_STYLE.to_prompt()

    assert "manga" in prompt
    assert "manhwa" in prompt
    assert "cross-hatching" in prompt
    assert "cel shading" in prompt


def test_custom_art_style():

    style = ArtStyle(
        colouring="Monochrome ink with selective red accents"
    )

    assert "Monochrome ink" in style.to_prompt()

    assert style.medium == DEFAULT_ART_STYLE.medium

    assert style.colouring != DEFAULT_ART_STYLE.colouring
    
    

# ==========================================
# Contextual Prompt Builder tests
# ==========================================

def test_contextual_prompt():

    response = ContextualScene.model_validate(
        make_contextual_response()
    )

    prompt = build_contextual_prompt(response.scene)

    assert "Alex" in prompt
    assert "Short black hair, blue uniform" in prompt
    assert "Spaceship" in prompt
    assert "Control panel" in prompt
    assert "manga" in prompt
    assert "manhwa" in prompt
    assert "cross-hatching" in prompt
    assert "cel shading" in prompt
    assert "Single full-page" in prompt


def test_contextual_prompt_deterministic():

    response = ContextualScene.model_validate(
        make_contextual_response()
    )

    first = build_contextual_prompt(response.scene)
    second = build_contextual_prompt(response.scene)

    assert first == second


def test_contextual_prompt_custom_style():

    response = ContextualScene.model_validate(
        make_contextual_response()
    )

    style = ArtStyle(
        colouring="Monochrome ink with selective red accents"
    )

    prompt = build_contextual_prompt(
        response.scene,
        art_style=style
    )

    assert "Monochrome ink" in prompt


def test_contextual_prompt_excludes_unrelated_memory():

    data = make_contextual_response()

    data["memory_update"]["summary"] = (
        "Alex previously abandoned a laser rifle."
    )

    response = ContextualScene.model_validate(data)

    prompt = build_contextual_prompt(response.scene)

    assert "laser rifle" not in prompt



# ==========================================
# Visual Reference Manager tests
# ==========================================

def test_combined_style_and_character_reference(tmp_path):

    manager = ReferenceManager()

    path = tmp_path / "reference.png"

    manager.register_style(path, source_page=1)

    manager.register_character(
        "Alex", path, source_page=1
    )

    scene = ContextualScene.model_validate(
        make_contextual_response()
    ).scene

    selection = manager.select(scene, page_number=2)

    assert len(selection.paths) == 1
    assert "Reference image 0" in selection.instructions
    assert "artistic reference" in selection.instructions
    assert "Alex" in selection.instructions


def test_future_reference_excluded(tmp_path):

    manager = ReferenceManager()

    path = tmp_path / "future.png"

    manager.register_style(path, source_page=5)

    manager.register_character(
        "Alex", path, source_page=5
    )

    scene = ContextualScene.model_validate(
        make_contextual_response()
    ).scene

    for page in (2, 5):

        selection = manager.select(scene, page_number=page)

        assert selection.paths == ()
        assert selection.instructions == ""


def test_absent_character_reference_excluded(tmp_path):

    manager = ReferenceManager()

    manager.register_character(
        "Unknown character",
        tmp_path / "unknown.png",
        source_page=1
    )

    scene = ContextualScene.model_validate(
        make_contextual_response()
    ).scene

    selection = manager.select(scene, page_number=2)

    assert selection.paths == ()


def test_reference_budget(tmp_path):

    manager = ReferenceManager()

    style_path = tmp_path / "style.png"
    character_path = tmp_path / "character.png"

    manager.register_style(style_path, source_page=1)

    manager.register_character(
        "Alex", character_path, source_page=1
    )

    scene = ContextualScene.model_validate(
        make_contextual_response()
    ).scene

    selection = manager.select(
        scene,
        page_number=2,
        max_references=1
    )

    assert selection.paths == (style_path.resolve(),)


def test_reference_book_isolation(tmp_path):

    first_book = ReferenceManager()
    second_book = ReferenceManager()

    first_book.register_style(
        tmp_path / "style.png",
        source_page=1
    )

    scene = ContextualScene.model_validate(
        make_contextual_response()
    ).scene

    selection = second_book.select(
        scene,
        page_number=2
    )

    assert selection.paths == ()


# ==========================================
# Isolated Character Reference tests
# ==========================================

@pytest.fixture
def mock_portrait_generator(monkeypatch):

    calls = []

    def fake_generate_image(prompt):

        calls.append(prompt)

        output = BytesIO()

        Image.new(
            "RGB",
            (64, 64),
            color="green"
        ).save(output, format="PNG")

        return output.getvalue()

    monkeypatch.setattr(
        "src.character_references.generate_image",
        fake_generate_image
    )

    return calls


def test_character_portrait_reuse(
    tmp_path,
    mock_portrait_generator
):

    manager = CharacterReferenceManager(tmp_path)

    scene = ContextualScene.model_validate(
        make_contextual_response()
    ).scene

    first = manager.prepare(scene, page_number=1)
    second = manager.prepare(scene, page_number=2)

    assert len(first.paths) == 1
    assert first.paths == second.paths
    assert first.paths[0].is_file()

    assert len(mock_portrait_generator) == 1
    assert "Alex" in first.instructions


def test_portrait_disk_cache(
    tmp_path,
    mock_portrait_generator
):

    scene = ContextualScene.model_validate(
        make_contextual_response()
    ).scene

    first_manager = CharacterReferenceManager(tmp_path)

    first = first_manager.prepare(
        scene,
        page_number=1
    )

    second_manager = CharacterReferenceManager(tmp_path)

    second = second_manager.prepare(
        scene,
        page_number=1
    )

    assert first.paths == second.paths
    assert len(mock_portrait_generator) == 1


def test_character_portrait_budget(
    tmp_path,
    mock_portrait_generator
):

    manager = CharacterReferenceManager(
        tmp_path,
        max_portraits=1
    )

    data = make_contextual_response()

    data["scene"]["characters"].append({
        "name": "Jordan",
        "appearance": "Silver hair, black uniform"
    })

    scene = ContextualScene.model_validate(data).scene

    selection = manager.prepare(scene, page_number=1)

    assert len(selection.paths) == 1
    assert len(mock_portrait_generator) == 1


def test_multiple_character_portraits(
    tmp_path,
    mock_portrait_generator
):

    manager = CharacterReferenceManager(tmp_path)

    data = make_contextual_response()

    data["scene"]["characters"].append({
        "name": "Jordan",
        "appearance": "Silver hair, black uniform"
    })

    scene = ContextualScene.model_validate(data).scene

    selection = manager.prepare(scene, page_number=1)

    assert len(selection.paths) == 2

    assert selection.paths[0] != selection.paths[1]

    assert "Reference image 0 depicts Alex" in (
        selection.instructions
    )

    assert "Reference image 1 depicts Jordan" in (
        selection.instructions
    )

    assert len(mock_portrait_generator) == 2


def test_portrait_future_page_protection(
    tmp_path,
    mock_portrait_generator
):

    manager = CharacterReferenceManager(tmp_path)

    scene = ContextualScene.model_validate(
        make_contextual_response()
    ).scene

    manager.prepare(scene, page_number=3)

    with pytest.raises(ValueError, match="sequentially"):

        manager.prepare(scene, page_number=2)

    assert len(mock_portrait_generator) == 1


def test_absent_character_portraits(
    tmp_path,
    mock_portrait_generator
):

    manager = CharacterReferenceManager(tmp_path)

    data = make_contextual_response()

    scene = ContextualScene.model_validate(data).scene

    manager.prepare(scene, page_number=1)

    data["scene"]["characters"] = []

    empty_scene = ContextualScene.model_validate(data).scene

    selection = manager.prepare(
        empty_scene,
        page_number=2
    )

    assert selection.paths == ()
    assert selection.instructions == ""
    assert len(mock_portrait_generator) == 1
