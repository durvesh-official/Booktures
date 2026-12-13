import json

import pytest

from src.character_references import CharacterReferenceManager
from src.prompt_builder import build_contextual_prompt, character_appearance
from src.scene_analyzer import analyze_page, migrate_grounded_analysis
from src.schemas import MemoryUpdate, ObjectMemory, PageAnalysis
from src.context_manager import ContextManager, MAX_CONTEXT_CHARS


def test_one_grounded_frame_and_end_of_page_possessions(monkeypatch):
    """Past actions belong in memory; only the chosen frame reaches FLUX."""
    text = (
        "Iris had left her pole by the kiln. At the riverbank, Iris and Taro "
        "watched the ferry. She carried a chart and he carried a lamp."
    )
    objects = [
        dict(name=name, description=description, holder=holder, location="Workshop", state="intact")
        for name, description, holder in (
            ("pole", "ash pole", "Iris"), ("lamp", "brass lamp", "Taro"),
            ("chart", "folded chart", "Iris"),
        )
    ]
    left_behind = dict(objects[0], holder="", location="Beside the kiln", state="abandoned")
    response = {
        "scene": {
            "frame_time": "main_timeline",
            "selected_excerpt": "At the riverbank, Iris and Taro watched the ferry.",
            "characters": [
                {"name": "Iris", "appearance": "curly hair, blue coat, carrying a pole"},
                {"name": "Taro", "appearance": "black hair and holding a lamp"},
            ],
            "location": "Riverbank with the ferry in the distance",
            "objects": ["folded chart in Iris's hands", "brass lamp in Taro's hands"],
            "actions": ["Iris and Taro watch the ferry"],
            "visual_focus": "Iris and Taro face the ferry from the riverbank",
            "atmosphere": "calm",
        },
        "memory_update": {
            "summary": text,
            "characters": [{"name": "Iris", "appearance": "curly hair, blue coat, holding a chart"}],
            "locations": [],
            "objects": [dict(left_behind, excerpt="Iris had left her pole by the kiln")],
        },
        "skip_reason": None,
        "holder_locations": [
            {"holder": "iris", "location": "Riverbank"},
            {"holder": "Taro", "location": "Riverbank"},
        ],
    }
    objects[1]["description"] *= MAX_CONTEXT_CHARS
    context = ContextManager()
    context.advance(1, "Iris and Taro wait.", MemoryUpdate(
        summary="", characters=[], locations=[],
        objects=[ObjectMemory.model_validate(item) for item in objects],
    ))
    bounded = context.get_context(2, current_text=text)
    assert len(bounded) <= MAX_CONTEXT_CHARS
    assert "lamp" not in {item["name"] for item in json.loads(bounded)["objects"]}

    def provider(prompt, schema):
        return response

    monkeypatch.setattr("src.scene_analyzer.generate_json", provider)
    analysis = analyze_page(text, bounded)
    restored = PageAnalysis.model_validate_json(analysis.model_dump_json())
    assert restored == analysis
    assert restored.memory_update.characters[0].appearance == "curly hair, blue coat"
    context.advance(2, text, restored.memory_update, holder_locations=restored.holder_locations)
    final_objects = {item["name"]: item for item in context.snapshot()["objects"]}
    assert final_objects["pole"] == left_behind
    assert final_objects["lamp"] == dict(objects[1], location="Riverbank")
    assert final_objects["chart"] == dict(objects[2], location="Riverbank")

    prompt = build_contextual_prompt(analysis.scene)
    assert "folded chart in Iris's hands" in prompt
    assert "brass lamp in Taro's hands" in prompt
    assert "pole" not in prompt and "kiln" not in prompt

    response["scene"]["selected_excerpt"] = "Tomorrow, the ferry sinks."
    skipped = analyze_page(text, json.dumps({"objects": objects}))
    assert skipped.scene is None and skipped.frame_time is None
    assert skipped.memory_update.objects == [ObjectMemory.model_validate(left_behind)]
    assert skipped.issues[0].code == "invalid_evidence"


def test_portrait_prompt_excludes_carried_props(tmp_path, monkeypatch):
    from PIL import Image
    from io import BytesIO
    from src.schemas import Character, Scene

    output = BytesIO()
    Image.new("RGB", (32, 32)).save(output, format="PNG")
    prompts = []

    def generate(prompt):
        prompts.append(prompt)
        return output.getvalue()

    monkeypatch.setattr("src.character_references.generate_image", generate)
    scene = Scene(
        characters=[Character(name="Iris", appearance="curly hair, blue coat, gripping a pole")],
        location="Workshop", objects=["pole"], actions=["Iris raises the pole"],
        atmosphere="", visual_focus="Iris raises the pole",
    )
    manager = CharacterReferenceManager(tmp_path)
    manager.prepare(scene, 1)
    assert len(prompts) == 1
    assert "curly hair, blue coat" in prompts[0]
    assert "head-and-shoulders" in prompts[0]
    assert "pole" not in prompts[0]
    assert character_appearance("holding a pole") == ""


def test_context_prioritizes_unmentioned_possessions_of_current_characters(monkeypatch):
    from src.schemas import Character

    monkeypatch.setattr("src.context_manager.MAX_CONTEXT_CHARS", 410)
    context = ContextManager()
    objects = [
        ObjectMemory(name=name, holder=holder, location="Workshop", description="Brass " * 8, state="intact")
        for name, holder in [("compass", "Iris"), ("clock", "Taro"), ("lantern", "Taro")]
    ]
    context.advance(1, "Taro waits.", MemoryUpdate(
        summary="", characters=[Character(name="Iris", appearance="Curly hair")],
        locations=[], objects=objects,
    ))
    bounded = json.loads(context.get_context(2, current_text="Iris boards the ferry."))
    assert [item["name"] for item in bounded["objects"]] == ["compass"]

@pytest.mark.parametrize(("state", "holder"), [
    ("abandoned", ""), ("lost", ""), ("destroyed", ""), ("intact", "Taro"),
])
def test_explicit_object_update_overrides_holder_movement(state, holder):
    from src.schemas import HolderLocation

    context = ContextManager()
    object_before = ObjectMemory(
        name="key", description="iron key", holder="Iris", location="House", state="intact",
    )
    update = MemoryUpdate(summary="", characters=[], locations=[], objects=[object_before])
    context.advance(1, "Iris found the key.", update)
    explicit = object_before.model_copy(update={
        "holder": holder, "location": "Bridge", "state": state,
    })
    context.advance(
        2, "Everyone left the bridge.", update.model_copy(update={"objects": [explicit]}),
        holder_locations=[
            HolderLocation(holder="Iris", location="Forest"),
            HolderLocation(holder="Taro", location="Town"),
        ],
    )
    assert context.snapshot()["objects"] == [explicit.model_dump()]


@pytest.mark.parametrize("excerpt", ["", "   ", "...", "12 13", "waits", "The Return", "ris waits", "and the"])
def test_excerpt_rejects_empty_heading_and_partial_words(excerpt):
    from src.scene_analyzer import _validate_excerpt

    with pytest.raises(ValueError, match="Selected scene excerpt"):
        _validate_excerpt(excerpt, "The Return\n\nIris waits and the ferry approaches.\n\n12 13")


def test_excerpt_accepts_pdf_spacing_and_typographic_variants():
    from src.scene_analyzer import _validate_excerpt

    _validate_excerpt("Iris's lantern flickered", "Iris\u2019s lantern\n\uFB02ickered in the dark.")


def test_groq_page_schema_uses_required_closed_objects():
    from src.scene_analyzer import _GroundedPageAnalysis

    def check(node):
        if isinstance(node, dict):
            if "properties" in node:
                assert node.get("additionalProperties") is False
                assert set(node.get("required", [])) == set(node["properties"])
            for value in node.values():
                check(value)
        elif isinstance(node, list):
            for value in node:
                check(value)

    check(_GroundedPageAnalysis.model_json_schema())


@pytest.fixture
def cargo_analysis(monkeypatch):
    def provider(prompt, schema):
        assert "Freeze one instant" in prompt
        assert "Separately review the entire page" in prompt
        assert "object_coverage" not in schema["properties"]
        assert "excerpt" in schema["$defs"]["_GroundedObjectUpdate"]["required"]
        return response

    text = (
        "Jun raised the brass compass on the pier. "
        "Sera had stowed the spyglass aboard the cutter. "
        "Last winter on the ice: Jun wrestled the compass from the jaws of a seal. "
        "Back on the pier, Jun put the compass in Sera's hand and left. "
        "Sera pried a tide key out of a mooring post. Foam washed over the steps."
    )
    response = {
        "scene": {
            "frame_time": "main_timeline",
            "selected_excerpt": "Jun raised the brass compass on the pier.",
            "characters": [{"name": "Jun", "appearance": ""}],
            "location": "pier",
            "objects": ["brass compass in Jun's hand"],
            "actions": ["Jun raises his compass"],
            "visual_focus": "Jun holding up his brass compass",
            "atmosphere": "",
        },
        "memory_update": {
            "summary": "Jun gave Sera the compass, and she discovered a tide key.",
            "characters": [],
            "locations": [],
            "objects": [
                dict(name="compass", description="brass", holder="Sera",
                     location="pier", state="intact", excerpt="Jun put the compass in Sera's hand"),
                dict(name="tide key", description="", holder="Sera",
                     location="pier", state="", excerpt="Sera pried a tide key out of a mooring post"),
            ],
        },
        "skip_reason": None,
        "holder_locations": [],
    }
    monkeypatch.setattr("src.scene_analyzer.generate_json", provider)
    return text, response


@pytest.mark.parametrize("frame_time", ["main_timeline", "dramatized_flashback"])
def test_early_frame_and_enacted_flashback_keep_separate_final_custody(
    cargo_analysis, frame_time
):
    text, response = cargo_analysis
    if frame_time == "dramatized_flashback":
        response["scene"]["frame_time"] = frame_time
        response["scene"].update(
            selected_excerpt="Jun wrestled the compass from the jaws of a seal",
            location="ice",
            actions=["Jun wrestles a seal for the compass"],
            visual_focus="Jun retrieving the compass from a seal's jaws",
        )
    context = ContextManager()
    context.advance(1, "Jun arrived at the pier with the compass.", MemoryUpdate(
        summary="", characters=[], locations=[],
        objects=[ObjectMemory(
            name="compass", description="brass", holder="Jun", location="pier", state="intact"
        )],
    ))
    analysis = analyze_page(text, context.get_context(2, current_text=text))
    restored = PageAnalysis.model_validate_json(analysis.model_dump_json())
    assert restored.frame_time == frame_time
    assert restored.object_coverage == analysis.object_coverage
    prompt = build_contextual_prompt(restored.scene)
    assert "brass compass in Jun's hand" in prompt
    assert all(item not in prompt for item in ("Sera", "tide key", "spyglass", "foam"))
    context.advance(2, text, restored.memory_update)
    snapshot = context.snapshot()
    resumed = ContextManager.from_snapshot(snapshot)
    assert resumed.snapshot() == snapshot
    assert {item["name"]: item["holder"] for item in snapshot["objects"]} == {
        "compass": "Sera", "tide key": "Sera",
    }


def test_in_page_report_cannot_anchor_the_current_frame(cargo_analysis):
    text, response = cargo_analysis
    response["scene"]["frame_time"] = "reported_background"
    response["scene"]["selected_excerpt"] = "Sera had stowed the spyglass aboard the cutter."
    with pytest.raises(ValueError, match="frame_time"):
        analyze_page(text)


@pytest.mark.parametrize("excerpt", [None, "   ", "Sera bought a key in town"])
def test_grounded_object_rejects_missing_or_unsupported_evidence(cargo_analysis, excerpt):
    text, response = cargo_analysis
    record = response["memory_update"]["objects"][-1]
    if excerpt is None:
        record.pop("excerpt")
    else:
        record["excerpt"] = excerpt
    if excerpt is None:
        with pytest.raises(ValueError, match="(?i)excerpt"):
            analyze_page(text)
    else:
        result = analyze_page(text)
        assert result.scene is None and result.skip_reason
        assert result.issues[0].code == "invalid_evidence"
        assert [item.name for item in result.memory_update.objects] == ["compass"]
        assert [item.name for item in result.object_coverage] == ["compass"]
        assert excerpt not in result.model_dump_json()


@pytest.mark.parametrize("mismatch", ["omitted_update", "omitted_coverage", "different_name"])
def test_migration_rejects_legacy_cross_list_mismatch(cargo_analysis, mismatch):
    text, _ = cargo_analysis
    legacy = analyze_page(text)
    if mismatch == "omitted_update":
        legacy.memory_update.objects.pop()
    elif mismatch == "omitted_coverage":
        legacy.object_coverage.pop()
    else:
        legacy.object_coverage[-1].name = "mooring key"
    with pytest.raises(ValueError, match="Stored object evidence and memory updates must match"):
        migrate_grounded_analysis(legacy, text)


def test_grounded_update_produces_both_views_from_one_record(cargo_analysis):
    text, response = cargo_analysis
    scene = response["scene"]
    assert "tide key" not in " ".join(scene["objects"])
    analysis = analyze_page(text)
    assert {item.name for item in analysis.memory_update.objects} == {"compass", "tide key"}
    assert {item.name for item in analysis.object_coverage} == {"compass", "tide key"}
    assert migrate_grounded_analysis(analysis, text) == analysis
    assert "excerpt" not in analysis.memory_update.objects[-1].model_dump()


def test_complete_omission_does_not_create_an_unsupported_update(cargo_analysis):
    text, response = cargo_analysis
    response["memory_update"]["objects"].pop()
    analysis = analyze_page(text)
    # A valid shape and a grounded compass cannot prove the missing key was extracted.
    assert [item.name for item in analysis.memory_update.objects] == ["compass"]
    assert [item.name for item in analysis.object_coverage] == ["compass"]


def test_duplicate_grounded_object_rejected(cargo_analysis):
    text, response = cargo_analysis
    updates = response["memory_update"]["objects"]
    updates.append(dict(updates[-1], name=" TIDE KEY "))
    result = analyze_page(text)
    assert result.scene is None
    assert result.issues[0].code == "duplicate_identity"
    assert [item.name for item in result.memory_update.objects] == ["compass"]


@pytest.mark.parametrize("new_holder,state", [("", "abandoned"), ("Sera", "intact")])
def test_rejected_possession_change_freezes_only_the_affected_object(
    cargo_analysis, new_holder, state
):
    from src.page_pipeline import _advance_page_memory
    from src.page_preparation import PreparedPage
    from src.schemas import HolderLocation

    text, response = cargo_analysis
    previous_page = "Before dawn, Jun took the brass compass from the cabin."
    compass = ObjectMemory(
        name="compass", description="brass", holder="Jun", location="cabin", state="intact"
    )
    lamp = compass.model_copy(update={"name": "lamp"})
    context = ContextManager()
    context.advance(1, previous_page, MemoryUpdate(
        summary="Jun held the compass and lamp.", characters=[], locations=[],
        objects=[compass, lamp],
    ))
    response["memory_update"]["objects"][0].update(
        holder=new_holder, state=state, excerpt=previous_page
    )
    response["holder_locations"] = [{"holder": "Jun", "location": "pier"}]
    analysis = analyze_page(text, context.get_context(2, current_text=text))
    assert analysis.issues[0].code == "previous_page_evidence"
    assert analysis.scene is None
    assert previous_page not in analysis.model_dump_json()
    assert analysis.memory_update.summary == ""
    _advance_page_memory(context, PreparedPage(2, text, "page_002.png", None), analysis)

    snapshot = context.snapshot()
    assert snapshot["uncertain_objects"] == ["compass"]
    records = {item["name"]: item for item in snapshot["objects"]}
    assert records["compass"] == compass.model_dump()
    assert records["lamp"]["location"] == "pier"
    assert records["tide key"]["holder"] == "Sera"
    resumed = ContextManager.from_snapshot(snapshot)
    assert resumed.snapshot() == snapshot
    next_context = resumed.get_context(3, current_text="Jun looked for his compass.")
    visible = json.loads(next_context)
    assert visible["previous_page"] == text
    assert visible["uncertain_objects"] == ["compass"]
    assert visible["summary"] == ""
    assert "compass" not in {item["name"] for item in visible["objects"]}

    # An independently validated move alone cannot relocate the uncertain compass.
    clean_update = MemoryUpdate(summary="Jun left.", characters=[], locations=[], objects=[])
    resumed.advance(3, "Jun left for the hill.", clean_update,
                    holder_locations=[HolderLocation(holder="Jun", location="hill")])
    assert {item["name"]: item["location"] for item in resumed.snapshot()["objects"]} == {
        "compass": "cabin", "lamp": "hill", "tide key": "pier",
    }
    # Explicit grounded object evidence on a later page can resolve continuity.
    later = "Jun found his brass compass under a stone on the hill."
    response["memory_update"]["objects"] = [
        dict(compass.model_dump(), excerpt=later, location="hill")
    ]
    response["holder_locations"] = []
    response["scene"]["selected_excerpt"] = later
    resolved = analyze_page(later, resumed.get_context(4, current_text=later))
    assert resolved.scene is None
    assert resolved.issues[0].code == "uncertain_continuity"
    _advance_page_memory(resumed, PreparedPage(4, later, "page_004.png", None), resolved)
    assert resumed.snapshot()["uncertain_objects"] == []
    assert resumed.snapshot()["through_page"] == 4


def test_inconsistent_response_retains_independent_memory(cargo_analysis):
    text, response = cargo_analysis
    response["scene"]["visual_focus"] = " "
    response["skip_reason"] = "No scene"
    response["holder_locations"] = [
        {"holder": "Jun", "location": "hill"},
        {"holder": " jun ", "location": "pier"},
        {"holder": "Sera", "location": "dock"},
    ]
    analysis = analyze_page(text)
    assert analysis.scene is None
    assert {(item.scope, item.code) for item in analysis.issues} == {
        ("holder", "duplicate_identity"), ("scene", "conflicting_skip"),
        ("scene", "empty_visual_focus"),
    }
    assert [move.holder for move in analysis.holder_locations] == ["Sera"]
    assert [obj.name for obj in analysis.memory_update.objects] == ["compass", "tide key"]


def test_offline_guards_block_default_http_transport():
    import httpx

    import asyncio

    with httpx.Client(trust_env=False) as client:
        with pytest.raises(pytest.fail.Exception, match="mock external HTTP"):
            client.get("https://example.invalid")

    async def check_async_transport():
        async with httpx.AsyncClient(trust_env=False) as client:
            with pytest.raises(pytest.fail.Exception, match="mock external HTTP"):
                await client.get("https://example.invalid")

    asyncio.run(check_async_transport())
