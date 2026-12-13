from pathlib import Path
from pydantic import ValidationError
from hashlib import sha256
import json
from io import BytesIO
from time import perf_counter

from src.schemas import Scene
from src.art_style import ArtStyle
from src.character_references import CharacterReferenceManager
from src.schemas import PageAnalysis
from src.page_preparation import PreparedPage
from src.scene_analyzer import analyze_page
from src.page_pipeline import process_page
from src.pipeline import process_book
from src import page_pipeline

from src.page_preparation import (
    PreparedBook,
    get_skip_reason,
    prepare_pages
)

from src.context_manager import (
    ContextManager,
    MAX_CONTEXT_CHARS,
    MAX_PREVIOUS_PAGE_CHARS,
    MAX_SUMMARY_CHARS
)

from src.schemas import (
    Character,
    LocationMemory,
    ObjectMemory,
    MemoryUpdate
)


from src.storage_manager import (
    get_book_id,
    get_book_directory,
    save_json,
    load_json,
    save_image,
    is_valid_png
)

from src.pipeline_schemas import (
    PipelineConfig,
    PageResult,
    BookResult
)

import pymupdf
import pytest
from PIL import Image

from src.pdf_processor import validate_pdf
from src.progress import ProgressEvent

SAMPLE_PDF = (
    Path(__file__).resolve().parents[1]
    / "samples"
    / "booktures_sample.pdf"
)


# ==========================================
# PDF Validation Tests
# ==========================================


def test_validate_sample_pdf():

    assert validate_pdf(SAMPLE_PDF) == 5


def test_validate_missing_pdf(tmp_path):

    pdf_path = tmp_path / "missing.pdf"

    with pytest.raises(FileNotFoundError):
        validate_pdf(pdf_path)


def test_validate_directory(tmp_path):

    with pytest.raises(
        ValueError,
        match="not a directory"
    ):
        validate_pdf(tmp_path)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"This is not a valid PDF document."
    ]
)
def test_validate_invalid_pdf(tmp_path, content):

    pdf_path = tmp_path / "invalid.pdf"

    pdf_path.write_bytes(content)

    with pytest.raises(ValueError):
        validate_pdf(pdf_path)


def test_validate_non_pdf_file(tmp_path):

    image_path = tmp_path / "image.png"

    Image.new(
        "RGB",
        (32, 32),
        "white"
    ).save(image_path)

    with pytest.raises(
        ValueError,
        match="not a PDF"
    ):
        validate_pdf(image_path)


def test_validate_password_protected_pdf(tmp_path):

    pdf_path = tmp_path / "protected.pdf"

    with pymupdf.open() as document:

        document.new_page()

        document.save(
            pdf_path,
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw="owner-password",
            user_pw="user-password"
        )

    with pytest.raises(
        ValueError,
        match="Password-protected"
    ):
        validate_pdf(pdf_path)


def test_validate_blank_pdf(tmp_path):

    pdf_path = tmp_path / "blank.pdf"

    with pymupdf.open() as document:

        document.new_page()

        document.save(pdf_path)

    assert validate_pdf(pdf_path) == 1



# ==========================================
# Pipeline Schema Tests
# ==========================================


def make_completed_page(page_number=1):

    return PageResult(
        page_number=page_number,
        status="completed",
        original_page_path=f"pages/page_{page_number:03d}.png",
        illustration_path=(
            f"illustrations/page_{page_number:03d}.png"
        )
    )


def test_default_pipeline_config():

    config = PipelineConfig()

    assert config.render_dpi == 150
    assert config.max_portraits == 4


def test_custom_pipeline_config():

    config = PipelineConfig(
        render_dpi=200,
        max_portraits=0
    )

    assert config.render_dpi == 200
    assert config.max_portraits == 0


@pytest.mark.parametrize(
    "settings",
    [
        {"render_dpi": 0},
        {"render_dpi": -100},
        {"max_portraits": -1},
        {"render_dpi": "150"},
        {"unknown_setting": True}
    ]
)
def test_invalid_pipeline_config(settings):

    with pytest.raises(ValidationError):
        PipelineConfig(**settings)


def test_frozen_pipeline_config():

    config = PipelineConfig()

    with pytest.raises(ValidationError):
        config.render_dpi = 200


def test_completed_page_result():

    page = make_completed_page()

    assert page.page_number == 1
    assert page.status == "completed"
    assert page.illustration_path is not None


def test_skipped_page_result():

    page = PageResult(
        page_number=1,
        status="skipped",
        original_page_path="pages/page_001.png",
        message="Blank page"
    )

    assert page.status == "skipped"
    assert page.illustration_path is None


def test_failed_page_result():

    page = PageResult(
        page_number=1,
        status="failed",
        message="Image generation failed"
    )

    assert page.status == "failed"
    assert page.illustration_path is None


@pytest.mark.parametrize(
    "data",
    [
        {"page_number": 0, "status": "failed"},
        {"page_number": 1, "status": "invalid"},
        {"page_number": 1, "status": "completed"},
        {"page_number": 1, "status": "skipped"},
        {"page_number": 1, "status": "failed"},
        {
            "page_number": 1,
            "status": "failed",
            "illustration_path": "image.png",
            "message": "Error"
        }
    ]
)
def test_invalid_page_result(data):

    with pytest.raises(ValidationError):
        PageResult(**data)


def test_initial_book_result():

    result = BookResult(
        book_id="test_book",
        total_pages=5
    )

    assert result.completed_pages == 0
    assert result.processed_pages == 0
    assert result.progress == 0.0
    assert not result.is_complete


def test_partial_book_result():

    result = BookResult(
        book_id="test_book",
        total_pages=5,
        pages=[
            make_completed_page(1),

            PageResult(
                page_number=2,
                status="skipped",
                original_page_path="pages/page_002.png",
                message="Blank page"
            ),

            PageResult(
                page_number=3,
                status="failed",
                message="API error"
            )
        ]
    )

    assert result.completed_pages == 1
    assert result.skipped_pages == 1
    assert result.failed_pages == 1
    assert result.processed_pages == 2
    assert result.progress == 0.4
    assert not result.is_complete


def test_complete_book_result():

    result = BookResult(
        book_id="test_book",
        total_pages=2,
        pages=[
            make_completed_page(1),
            make_completed_page(2)
        ]
    )

    assert result.progress == 1.0
    assert result.is_complete


def test_non_sequential_book_results():

    with pytest.raises(ValidationError):

        BookResult(
            book_id="test_book",
            total_pages=5,
            pages=[
                make_completed_page(1),
                make_completed_page(3)
            ]
        )


def test_excess_book_results():

    with pytest.raises(ValidationError):

        BookResult(
            book_id="test_book",
            total_pages=1,
            pages=[
                make_completed_page(1),
                make_completed_page(2)
            ]
        )


def test_processing_after_failed_page():

    with pytest.raises(ValidationError):

        BookResult(
            book_id="test_book",
            total_pages=2,
            pages=[
                PageResult(
                    page_number=1,
                    status="failed",
                    message="API error"
                ),
                make_completed_page(2)
            ]
        )


def test_book_result_serialization():

    original = BookResult(
        book_id="test_book",
        total_pages=1,
        pages=[make_completed_page()]
    )

    serialized = original.model_dump_json()

    restored = BookResult.model_validate_json(serialized)

    assert restored == original
    assert restored.is_complete



# ==========================================
# Storage and Book Identification Tests
# ==========================================


def test_book_id_correctness(tmp_path):

    pdf_path = tmp_path / "sample.pdf"

    content = b"Sample book content"

    pdf_path.write_bytes(content)

    expected = sha256(content).hexdigest()

    assert get_book_id(pdf_path) == expected
    assert len(get_book_id(pdf_path)) == 64


def test_identical_content_same_book_id(tmp_path):

    first = tmp_path / "original.pdf"
    second = tmp_path / "renamed.pdf"

    first.write_bytes(b"Identical book content")
    second.write_bytes(b"Identical book content")

    assert get_book_id(first) == get_book_id(second)


def test_different_content_different_book_id(tmp_path):

    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"

    first_dir.mkdir()
    second_dir.mkdir()

    first = first_dir / "novel.pdf"
    second = second_dir / "novel.pdf"

    first.write_bytes(b"First novel")
    second.write_bytes(b"Second novel")

    assert get_book_id(first) != get_book_id(second)


def test_missing_book_file(tmp_path):

    with pytest.raises(FileNotFoundError):

        get_book_id(tmp_path / "missing.pdf")


def test_isolated_book_directories(tmp_path):

    first_id = sha256(b"First book").hexdigest()
    second_id = sha256(b"Second book").hexdigest()

    first = get_book_directory(tmp_path, first_id)
    second = get_book_directory(tmp_path, second_id)

    assert first != second
    assert first.parent == tmp_path
    assert second.parent == tmp_path

    assert first.name == first_id
    assert second.name == second_id

    assert not first.exists()


@pytest.mark.parametrize(
    "book_id",
    [
        "",
        "../escape",
        "A" * 64,
        "a" * 63,
        "g" * 64
    ]
)
def test_invalid_book_id(tmp_path, book_id):

    with pytest.raises(
        ValueError,
        match="Invalid book ID"
    ):

        get_book_directory(tmp_path, book_id)


# ==========================================
# Atomic Storage Tests
# ==========================================


def test_atomic_json_overwrite(tmp_path):

    path = tmp_path / "metadata.json"

    save_json({"version": 1}, path)
    save_json({"version": 2}, path)

    assert load_json(path) == {"version": 2}

    assert list(tmp_path.iterdir()) == [path]


def test_atomic_image_overwrite(tmp_path):

    path = tmp_path / "image.png"

    save_image(b"original bytes", path)

    result = save_image(b"updated bytes", path)

    assert path.read_bytes() == b"updated bytes"
    assert result == str(path)

    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("kind", ["json", "image"])
@pytest.mark.parametrize("existing", [True, False])
def test_atomic_replace_failure(
    tmp_path,
    monkeypatch,
    kind,
    existing
):

    path = tmp_path / f"output.{kind}"

    original_content = b"Previously saved content"

    if existing:
        path.write_bytes(original_content)

    def fail_replace(source, destination):

        raise OSError("Simulated replacement failure")

    monkeypatch.setattr(
        "src.storage_manager.os.replace",
        fail_replace
    )

    with pytest.raises(
        OSError,
        match="Simulated replacement failure"
    ):

        if kind == "json":

            save_json({"new": "content"}, path)

        else:

            save_image(b"New image content", path)

    if existing:

        assert path.read_bytes() == original_content
        assert list(tmp_path.iterdir()) == [path]

    else:

        assert not path.exists()
        assert list(tmp_path.iterdir()) == []


def test_json_serialization_failure(tmp_path):

    path = tmp_path / "metadata.json"

    original = {"status": "completed"}

    save_json(original, path)

    with pytest.raises(TypeError):

        save_json(
            {"invalid": object()},
            path
        )

    assert load_json(path) == original

    assert list(tmp_path.iterdir()) == [path]


# ==========================================
# Cached Image Validation Tests
# ==========================================


def test_valid_cached_png(tmp_path):

    path = tmp_path / "valid.png"

    Image.new(
        "RGB",
        (32, 32),
        "white"
    ).save(path)

    assert is_valid_png(path)


@pytest.mark.parametrize(
    "kind",
    [
        "missing",
        "corrupted",
        "jpeg",
        "directory"
    ]
)
def test_invalid_cached_png(tmp_path, kind):

    path = tmp_path / "invalid.png"

    if kind == "corrupted":

        path.write_bytes(b"Invalid image data")

    elif kind == "jpeg":

        Image.new(
            "RGB",
            (32, 32),
            "white"
        ).save(path, format="JPEG")

    elif kind == "directory":

        path.mkdir()

    assert not is_valid_png(path)



# ==========================================
# Narrative Memory Improvement Tests
# ==========================================


def make_memory_update(**changes):

    data = {
        "summary": "Narrative summary",
        "characters": [],
        "locations": [],
        "objects": []
    }

    data.update(changes)

    return MemoryUpdate(**data)


def make_large_context_manager():

    manager = ContextManager()

    for page_number in range(1, 301):

        manager.advance(
            page_number,
            f"Narrative page {page_number}",
            make_memory_update(
                characters=[
                    Character(
                        name=f"Character {page_number}",
                        appearance="Detailed appearance. " * 20
                    )
                ],
                locations=[
                    LocationMemory(
                        name=f"Location {page_number}",
                        description="Detailed environment. " * 20
                    )
                ],
                objects=[
                    ObjectMemory(
                        name=f"Object {page_number}",
                        description="Detailed object. " * 20,
                        holder="",
                        location="",
                        state="Intact"
                    )
                ]
            )
        )

    return manager


def test_bounded_long_book_context():

    manager = make_large_context_manager()

    context = manager.get_context(301)

    parsed = json.loads(context)

    assert len(context) <= MAX_CONTEXT_CHARS

    assert parsed["through_page"] == 300

    selected_count = (
        len(parsed["characters"])
        + len(parsed["locations"])
        + len(parsed["objects"])
    )

    assert 0 < selected_count < 900

    # Complete memory must remain available.
    snapshot = manager.snapshot()

    assert len(snapshot["characters"]) == 300
    assert len(snapshot["locations"]) == 300
    assert len(snapshot["objects"]) == 300


def test_old_entities_retrieved_when_relevant():

    manager = make_large_context_manager()

    context = json.loads(
        manager.get_context(
            301,
            current_text=(
                "Character 1 returned to Location 2 "
                "and discovered Object 3."
            )
        )
    )

    assert any(
        record["name"] == "Character 1"
        for record in context["characters"]
    )

    assert any(
        record["name"] == "Location 2"
        for record in context["locations"]
    )

    assert any(
        record["name"] == "Object 3"
        for record in context["objects"]
    )


def test_previous_page_entity_priority():

    manager = make_large_context_manager()

    manager.advance(
        301,
        "Character 1 returned.",
        make_memory_update()
    )

    context = json.loads(
        manager.get_context(302)
    )

    assert context["characters"][0]["name"] == (
        "Character 1"
    )


def test_recently_updated_entity_priority():

    manager = make_large_context_manager()

    manager.advance(
        301,
        "An appearance changed.",
        make_memory_update(
            characters=[
                Character(
                    name="Character 1",
                    appearance="Updated appearance"
                )
            ]
        )
    )

    context = json.loads(
        manager.get_context(302)
    )

    assert context["characters"][0]["name"] == (
        "Character 1"
    )

    assert context["characters"][0]["appearance"] == (
        "Updated appearance"
    )


def test_oversized_entity_does_not_block_other_entities():

    manager = ContextManager()

    manager.advance(
        1,
        "Two characters appeared.",
        make_memory_update(
            characters=[
                Character(
                    name="Alex",
                    appearance="A" * (MAX_CONTEXT_CHARS * 2)
                ),
                Character(
                    name="Jordan",
                    appearance="Black hair"
                )
            ]
        )
    )

    context = manager.get_context(
        2,
        current_text="Alex and Jordan appeared."
    )

    parsed = json.loads(context)

    assert len(context) <= MAX_CONTEXT_CHARS

    assert parsed["characters"] == [
        {
            "name": "Jordan",
            "appearance": "Black hair"
        }
    ]

    assert len(manager.snapshot()["characters"]) == 2


def test_summary_and_previous_page_limits():

    manager = ContextManager()

    manager.advance(
        1,
        "Long narrative text. " * 1000 + "Final sentence.",
        make_memory_update(
            summary="Long summary. " * 1000
        )
    )

    context = manager.get_context(2)

    parsed = json.loads(context)

    assert len(context) <= MAX_CONTEXT_CHARS

    assert len(parsed["summary"]) <= MAX_SUMMARY_CHARS

    assert len(parsed["previous_page"]) <= (
        MAX_PREVIOUS_PAGE_CHARS
    )

    assert parsed["previous_page"].endswith(
        "Final sentence."
    )


def test_context_budget_with_escaped_characters():

    manager = ContextManager()

    manager.advance(
        1,
        "\x00" * 10000,
        make_memory_update(
            summary="\x00" * 10000
        )
    )

    context = manager.get_context(2)

    assert len(context) <= MAX_CONTEXT_CHARS

    assert json.loads(context)["through_page"] == 1


def test_skip_page_preserves_narrative_memory():

    manager = ContextManager()

    manager.advance(
        1,
        "Alex entered the spaceship.",
        make_memory_update(
            summary="Alex arrived.",
            characters=[
                Character(
                    name="Alex",
                    appearance="Blue uniform"
                )
            ]
        )
    )

    before = manager.snapshot()

    manager.skip_page(2)
    manager.skip_page(3)

    after = manager.snapshot()

    before["through_page"] = 3

    assert after == before

    context = json.loads(
        manager.get_context(4)
    )

    assert context["through_page"] == 3

    assert context["previous_page"] == (
        "Alex entered the spaceship."
    )


def test_skip_initial_page():

    manager = ContextManager()

    manager.skip_page(1)

    context = json.loads(
        manager.get_context(2)
    )

    assert context["through_page"] == 1
    assert context["previous_page"] == ""
    assert context["summary"] == ""


@pytest.mark.parametrize("page_number", [0, 2])
def test_skip_page_order_enforcement(page_number):

    manager = ContextManager()

    with pytest.raises(ValueError, match="Expected page 1"):

        manager.skip_page(page_number)

    assert manager.snapshot()["through_page"] == 0


def test_context_snapshot_roundtrip(tmp_path):

    manager = make_large_context_manager()

    manager.skip_page(301)

    path = tmp_path / "context.json"

    save_json(manager.snapshot(), path)

    restored = ContextManager.from_snapshot(
        load_json(path)
    )

    assert restored.snapshot() == manager.snapshot()

    assert restored.get_context(
        302,
        current_text="Character 1 returned."
    ) == manager.get_context(
        302,
        current_text="Character 1 returned."
    )

    restored.advance(
        302,
        "The story continued.",
        make_memory_update()
    )

    assert restored.snapshot()["through_page"] == 302

    assert manager.snapshot()["through_page"] == 301


def test_context_snapshot_isolation():

    manager = ContextManager()

    manager.advance(
        1,
        "Alex appeared.",
        make_memory_update(
            characters=[
                Character(
                    name="Alex",
                    appearance="Blue uniform"
                )
            ]
        )
    )

    snapshot = manager.snapshot()

    snapshot["characters"][0]["appearance"] = (
        "Red uniform"
    )

    assert manager.snapshot()["characters"][0][
        "appearance"
    ] == "Blue uniform"

    restored = ContextManager.from_snapshot(
        snapshot
    )

    snapshot["characters"][0]["appearance"] = (
        "Green uniform"
    )

    assert restored.snapshot()["characters"][0][
        "appearance"
    ] == "Red uniform"


@pytest.mark.parametrize(
    "changes",
    [
        {"through_page": -1},
        {"through_page": "1"},
        {"unexpected_field": True},
        {"characters": [{"name": "Alex"}]},
        {"summary": "Invalid initial memory"}
    ]
)
def test_invalid_context_snapshot(changes):

    snapshot = ContextManager().snapshot()

    snapshot.update(changes)

    with pytest.raises(ValueError):

        ContextManager.from_snapshot(snapshot)


def test_duplicate_snapshot_entities_rejected():

    manager = ContextManager()

    snapshot = manager.snapshot()

    snapshot["through_page"] = 1

    snapshot["characters"] = [
        {
            "name": "Alex",
            "appearance": "Blue uniform"
        },
        {
            "name": "ALEX",
            "appearance": "Red uniform"
        }
    ]

    with pytest.raises(ValueError, match="Duplicate"):

        ContextManager.from_snapshot(snapshot)



# ==========================================
# Persistent Character Portrait Tests
# ==========================================


@pytest.fixture
def portrait_calls(monkeypatch):

    calls = []

    def fake_generate_image(prompt):

        calls.append(prompt)

        output = BytesIO()

        Image.new(
            "RGB",
            (64, 64),
            "green"
        ).save(output, format="PNG")

        return output.getvalue()

    monkeypatch.setattr(
        "src.character_references.generate_image",
        fake_generate_image
    )

    return calls


def make_portrait_scene(
    name="Alex",
    appearance="Black hair, blue uniform"
):

    return Scene(
        characters=[
            Character(
                name=name,
                appearance=appearance
            )
        ],
        location="Spaceship",
        objects=[],
        actions=["Walking"],
        atmosphere="Calm",
        visual_focus=f"{name} walking"
    )


def test_resume_portrait_across_pages(
    tmp_path,
    portrait_calls
):

    first_manager = CharacterReferenceManager(
        tmp_path
    )

    first = first_manager.prepare(
        make_portrait_scene(),
        page_number=1
    )

    second_manager = CharacterReferenceManager(
        tmp_path
    )

    second = second_manager.prepare(
        make_portrait_scene(
            name="ALEX",
            appearance="Black hair, spacesuit"
        ),
        page_number=50
    )

    assert first.paths == second.paths

    assert len(portrait_calls) == 1

    manifest = load_json(
        tmp_path / "portraits.json"
    )

    assert manifest["portraits"]["alex"][
        "source_page"
    ] == 1


def test_persistent_portrait_budget(
    tmp_path,
    portrait_calls
):

    first_manager = CharacterReferenceManager(
        tmp_path,
        max_portraits=1
    )

    first_manager.prepare(
        make_portrait_scene(),
        page_number=1
    )

    second_manager = CharacterReferenceManager(
        tmp_path,
        max_portraits=1
    )

    selection = second_manager.prepare(
        make_portrait_scene(name="Jordan"),
        page_number=2
    )

    assert selection.paths == ()

    assert len(portrait_calls) == 1

    manifest = load_json(
        tmp_path / "portraits.json"
    )

    assert len(manifest["portraits"]) == 1


def test_restart_rejects_future_portrait(
    tmp_path,
    portrait_calls
):

    first_manager = CharacterReferenceManager(
        tmp_path
    )

    first_manager.prepare(
        make_portrait_scene(),
        page_number=10
    )

    restored = CharacterReferenceManager(
        tmp_path
    )

    with pytest.raises(
        ValueError,
        match="sequentially"
    ):

        restored.prepare(
            make_portrait_scene(),
            page_number=5
        )

    assert len(portrait_calls) == 1


@pytest.mark.parametrize(
    "damage",
    ["missing", "corrupted"]
)
def test_repair_portrait_from_original_prompt(
    tmp_path,
    portrait_calls,
    damage
):

    first_manager = CharacterReferenceManager(
        tmp_path
    )

    first = first_manager.prepare(
        make_portrait_scene(),
        page_number=1
    )

    path = first.paths[0]

    original_prompt = portrait_calls[0]

    if damage == "missing":

        path.unlink()

    else:

        path.write_bytes(b"Invalid image data")

    restored = CharacterReferenceManager(
        tmp_path
    )

    repaired = restored.prepare(
        make_portrait_scene(
            appearance="Silver armour, long beard"
        ),
        page_number=20
    )

    assert repaired.paths == first.paths

    assert is_valid_png(path)

    assert len(portrait_calls) == 2

    assert portrait_calls[1] == original_prompt


def test_failed_portrait_keeps_allocation(
    tmp_path,
    portrait_calls,
    monkeypatch
):

    manager = CharacterReferenceManager(
        tmp_path,
        max_portraits=1
    )

    def fail_generation(prompt):

        portrait_calls.append(prompt)

        raise RuntimeError(
            "Simulated API failure"
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.character_references.generate_image",
            fail_generation
        )

        with pytest.raises(
            RuntimeError,
            match="Simulated API failure"
        ):

            manager.prepare(
                make_portrait_scene(),
                page_number=1
            )

    manifest = load_json(
        tmp_path / "portraits.json"
    )

    assert "alex" in manifest["portraits"]

    restored = CharacterReferenceManager(
        tmp_path,
        max_portraits=1
    )

    # The failed allocation still occupies a slot.
    other = restored.prepare(
        make_portrait_scene(name="Jordan"),
        page_number=1
    )

    assert other.paths == ()

    assert len(portrait_calls) == 1

    # Retry the originally allocated character.
    repaired = restored.prepare(
        make_portrait_scene(),
        page_number=1
    )

    assert len(repaired.paths) == 1

    assert is_valid_png(repaired.paths[0])

    assert len(portrait_calls) == 2


@pytest.mark.parametrize(
    "change",
    ["style", "model", "budget"]
)
def test_portrait_config_change_rejected(
    tmp_path,
    portrait_calls,
    monkeypatch,
    change
):

    manager = CharacterReferenceManager(
        tmp_path
    )

    manager.prepare(
        make_portrait_scene(),
        page_number=1
    )

    settings = {}

    if change == "style":

        settings["art_style"] = ArtStyle(
            medium="Different artistic medium"
        )

    elif change == "model":

        monkeypatch.setattr(
            "src.character_references.MODEL",
            "different-model"
        )

    else:

        settings["max_portraits"] = 2

    with pytest.raises(
        ValueError,
        match="configuration mismatch"
    ):

        CharacterReferenceManager(
            tmp_path,
            **settings
        )

    assert len(portrait_calls) == 1


@pytest.mark.parametrize(
    "damage",
    [
        "invalid_json",
        "invalid_source_page",
        "invalid_character_key",
        "budget_exceeded"
    ]
)
def test_corrupt_portrait_manifest(
    tmp_path,
    portrait_calls,
    damage
):

    manager = CharacterReferenceManager(
        tmp_path,
        max_portraits=1
    )

    manager.prepare(
        make_portrait_scene(),
        page_number=1
    )

    path = tmp_path / "portraits.json"

    if damage == "invalid_json":

        path.write_text(
            "{invalid json",
            encoding="utf-8"
        )

    else:

        manifest = load_json(path)

        portraits = manifest["portraits"]

        if damage == "invalid_source_page":

            portraits["alex"]["source_page"] = 0

        elif damage == "invalid_character_key":

            portraits["ALEX"] = portraits.pop("alex")

        else:

            portraits["jordan"] = portraits["alex"].copy()

        save_json(manifest, path)

    with pytest.raises(
        ValueError,
        match="Invalid portrait manifest"
    ):

        CharacterReferenceManager(
            tmp_path,
            max_portraits=1
        )

    assert len(portrait_calls) == 1


def test_missing_portrait_manifest_with_images(
    tmp_path,
    portrait_calls
):

    manager = CharacterReferenceManager(
        tmp_path
    )

    manager.prepare(
        make_portrait_scene(),
        page_number=1
    )

    (tmp_path / "portraits.json").unlink()

    with pytest.raises(
        ValueError,
        match="manifest is missing"
    ):

        CharacterReferenceManager(tmp_path)

    assert len(portrait_calls) == 1


def test_disabled_portraits(
    tmp_path,
    portrait_calls
):

    manager = CharacterReferenceManager(
        tmp_path,
        max_portraits=0
    )

    selection = manager.prepare(
        make_portrait_scene(),
        page_number=1
    )

    assert selection.paths == ()

    assert selection.instructions == ""

    assert portrait_calls == []


def test_allocation_write_failure_no_api(
    tmp_path,
    portrait_calls,
    monkeypatch
):

    manager = CharacterReferenceManager(
        tmp_path
    )

    def fail_save(data, path):

        raise OSError(
            "Simulated storage failure"
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.character_references.save_json",
            fail_save
        )

        with pytest.raises(
            OSError,
            match="Simulated storage failure"
        ):

            manager.prepare(
                make_portrait_scene(),
                page_number=1
            )

    assert portrait_calls == []

    assert not (
        tmp_path / "portraits.json"
    ).exists()

    selection = manager.prepare(
        make_portrait_scene(),
        page_number=1
    )

    assert len(selection.paths) == 1

    assert len(portrait_calls) == 1



# ==========================================
# Page Eligibility Tests
# ==========================================


@pytest.mark.parametrize(
    "text, should_skip",
    [
        ("", True),

        ("   \n\n   ", True),

        ("CHAPTER 1", True),

        ("Chapter VII", True),

        ("Prologue", True),

        (
            "Chapter 1\nAlex entered the room.",
            False
        ),

        (
            "He disappeared.",
            False
        ),

        (
            "Contents",
            False
        ),

        (
            "Table of Contents\n"
            "Chapter One ........ 5\n"
            "Chapter Two ........ 12",
            True
        ),

        (
            "Copyright © 2026\n"
            "All rights reserved.",
            True
        ),

        (
            "Copyright © 2026\n"
            "All rights reserved.\n"
            "Alex entered the room.",
            False
        ),

        (
            "The Last Kingdom",
            False
        )
    ]
)
def test_page_eligibility(text, should_skip):

    assert (
        get_skip_reason(text) is not None
    ) == should_skip


# ==========================================
# Page Preparation Tests
# ==========================================


def create_preparation_test_pdf(
    path,
    narrative="Alex entered the spaceship."
):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with pymupdf.open() as document:

        page = document.new_page()

        page.insert_text(
            (72, 72),
            "Chapter 1"
        )

        page = document.new_page()

        page.insert_text(
            (72, 72),
            narrative
        )

        # Intentionally blank third page.
        document.new_page()

        document.save(path)

    return path


def test_prepare_book_pages(tmp_path):

    pdf_path = create_preparation_test_pdf(
        tmp_path / "book.pdf"
    )

    book = prepare_pages(
        pdf_path,
        tmp_path / "storage"
    )

    assert isinstance(book, PreparedBook)

    assert book.book_id == get_book_id(pdf_path)

    assert book.total_pages == 3

    assert [
        page.page_number
        for page in book.pages
    ] == [1, 2, 3]

    assert not book.pages[0].should_analyze

    assert book.pages[1].should_analyze

    assert not book.pages[2].should_analyze

    assert book.pages[1].text == (
        "Alex entered the spaceship."
    )

    assert (
        book.book_dir / "pages.json"
    ).is_file()

    for page in book.pages:

        assert is_valid_png(
            page.original_page_path
        )


def test_reuse_prepared_book(
    tmp_path,
    monkeypatch
):

    pdf_path = create_preparation_test_pdf(
        tmp_path / "book.pdf"
    )

    storage_root = tmp_path / "storage"

    first = prepare_pages(
        pdf_path,
        storage_root
    )

    renamed_pdf = tmp_path / "renamed.pdf"

    renamed_pdf.write_bytes(
        pdf_path.read_bytes()
    )

    def unexpected_operation(*args, **kwargs):

        pytest.fail(
            "Cached book should not be regenerated"
        )

    monkeypatch.setattr(
        "src.page_preparation.extract_pages",
        unexpected_operation
    )

    monkeypatch.setattr(
        "src.pdf_processor.save_image",
        unexpected_operation
    )

    second = prepare_pages(
        renamed_pdf,
        storage_root
    )

    assert second == first


def test_repair_corrupted_original_page(
    tmp_path,
    monkeypatch
):

    pdf_path = create_preparation_test_pdf(
        tmp_path / "book.pdf"
    )

    storage_root = tmp_path / "storage"

    first = prepare_pages(
        pdf_path,
        storage_root
    )

    damaged_path = Path(
        first.pages[1].original_page_path
    )

    damaged_path.write_bytes(
        b"Corrupted image"
    )

    saved_paths = []

    def track_save_image(image_bytes, path):

        saved_paths.append(Path(path))

        return save_image(
            image_bytes,
            path
        )

    monkeypatch.setattr(
        "src.pdf_processor.save_image",
        track_save_image
    )

    second = prepare_pages(
        pdf_path,
        storage_root
    )

    assert second == first

    assert saved_paths == [damaged_path]

    assert is_valid_png(damaged_path)


def test_page_cache_dpi_mismatch(tmp_path):

    pdf_path = create_preparation_test_pdf(
        tmp_path / "book.pdf"
    )

    storage_root = tmp_path / "storage"

    prepare_pages(
        pdf_path,
        storage_root,
        render_dpi=150
    )

    with pytest.raises(
        ValueError,
        match="configuration mismatch"
    ):

        prepare_pages(
            pdf_path,
            storage_root,
            render_dpi=200
        )


@pytest.mark.parametrize(
    "damage",
    [
        "invalid_json",
        "invalid_page_order"
    ]
)
def test_invalid_page_cache(
    tmp_path,
    damage
):

    pdf_path = create_preparation_test_pdf(
        tmp_path / "book.pdf"
    )

    storage_root = tmp_path / "storage"

    book = prepare_pages(
        pdf_path,
        storage_root
    )

    path = book.book_dir / "pages.json"

    if damage == "invalid_json":

        path.write_text(
            "{invalid json",
            encoding="utf-8"
        )

    else:

        cache = load_json(path)

        cache["pages"][0]["page_number"] = 2

        save_json(cache, path)

    with pytest.raises(ValueError):

        prepare_pages(
            pdf_path,
            storage_root
        )


def test_missing_page_cache_with_images(tmp_path):

    pdf_path = create_preparation_test_pdf(
        tmp_path / "book.pdf"
    )

    storage_root = tmp_path / "storage"

    book = prepare_pages(
        pdf_path,
        storage_root
    )

    (book.book_dir / "pages.json").unlink()

    with pytest.raises(
        ValueError,
        match="Page cache is missing"
    ):

        prepare_pages(
            pdf_path,
            storage_root
        )


def test_prepared_book_isolation(tmp_path):

    first_pdf = create_preparation_test_pdf(
        tmp_path / "first" / "novel.pdf",
        narrative="A spaceship entered orbit."
    )

    second_pdf = create_preparation_test_pdf(
        tmp_path / "second" / "novel.pdf",
        narrative="A dragon flew over the castle."
    )

    storage_root = tmp_path / "storage"

    first = prepare_pages(
        first_pdf,
        storage_root
    )

    second = prepare_pages(
        second_pdf,
        storage_root
    )

    assert first.book_id != second.book_id

    assert first.book_dir != second.book_dir

    assert first.pages[1].text != (
        second.pages[1].text
    )

    assert first.pages[1].original_page_path != (
        second.pages[1].original_page_path
    )


# ==========================================
# Page Analysis and Single-Page Pipeline Tests
# ==========================================


def make_page_analysis():

    return PageAnalysis(
        scene=make_portrait_scene(),
        memory_update=make_memory_update(
            summary="Alex changed into a red spacesuit.",
            characters=[
                Character(
                    name="Alex",
                    appearance="Red spacesuit"
                )
            ]
        ),
        skip_reason=None,
        frame_time="main_timeline",
    )


@pytest.mark.parametrize(
    "change",
    [
        "missing_memory",
        "conflicting_skip_reason",
        "missing_skip_reason",
        "empty_visual_focus",
        "duplicate_memory_entity"
    ]
)
def test_invalid_page_analysis(change):

    data = make_page_analysis().model_dump()

    if change == "missing_memory":

        data["memory_update"] = None

    elif change == "conflicting_skip_reason":

        data["skip_reason"] = "Blank page"

    elif change == "missing_skip_reason":

        data["scene"] = None

    elif change == "empty_visual_focus":

        data["scene"]["visual_focus"] = ""

    else:

        data["memory_update"]["characters"].append(
            {
                "name": "ALEX",
                "appearance": "Different appearance"
            }
        )

    with pytest.raises(ValidationError):

        PageAnalysis.model_validate(data)


def test_page_analyzer_single_request(monkeypatch):

    calls = []

    def fake_generate_json(prompt, schema):

        calls.append(prompt)

        assert "holder_locations" in schema["required"]
        assert "selected_excerpt" in schema["$defs"]["_SelectedScene"]["required"]

        assert "PAGE ELIGIBILITY REQUIREMENTS" in prompt

        narrative = json.loads(
            prompt.rsplit("Narrative data:", 1)[1]
        )

        assert narrative["current_page"] == (
            "Alex opened the door."
        )

        data = make_page_analysis().model_dump()
        data["scene"]["selected_excerpt"] = "Alex opened the door."
        data["scene"]["frame_time"] = data.pop("frame_time")
        data.pop("object_coverage")
        data.pop("issues")
        data["holder_locations"] = []
        return data

    monkeypatch.setattr(
        "src.scene_analyzer.generate_json",
        fake_generate_json
    )

    analysis = analyze_page(
        "Alex opened the door.",
        ContextManager().get_context(1)
    )

    assert analysis.scene is not None

    assert analysis.memory_update is not None

    assert len(calls) == 1


# ==========================================
# Integration Test Helpers
# ==========================================


def make_pipeline_page(
    tmp_path,
    page_number=1,
    text="Alex opened the door.",
    skip_reason=None
):

    path = (
        tmp_path
        / "pages"
        / f"page_{page_number:03d}.png"
    )

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    Image.new(
        "RGB",
        (64, 64),
        "white"
    ).save(path)

    return PreparedPage(
        page_number=page_number,
        text=text,
        original_page_path=str(path),
        skip_reason=skip_reason
    )


@pytest.fixture
def pipeline_calls(monkeypatch):

    calls = {
        "analysis": [],
        "portraits": [],
        "illustrations": []
    }

    output = BytesIO()

    Image.new(
        "RGB",
        (64, 64),
        "green"
    ).save(output, format="PNG")

    image_bytes = output.getvalue()

    def fake_generate_json(prompt, schema):

        narrative = json.loads(
            prompt.rsplit("Narrative data:", 1)[1]
        )

        calls["analysis"].append(narrative)

        data = make_page_analysis().model_dump()
        data["scene"]["selected_excerpt"] = narrative["current_page"]
        data["scene"]["frame_time"] = data.pop("frame_time")
        data.pop("object_coverage")
        data.pop("issues")
        data["holder_locations"] = []
        return data

    def fake_portrait(prompt):

        calls["portraits"].append(prompt)

        return image_bytes

    def fake_illustration(
        prompt,
        *,
        reference_images=()
    ):

        calls["illustrations"].append(
            (prompt, reference_images)
        )

        return image_bytes

    monkeypatch.setattr(
        "src.scene_analyzer.generate_json",
        fake_generate_json
    )

    monkeypatch.setattr(
        "src.character_references.generate_image",
        fake_portrait
    )

    monkeypatch.setattr(
        "src.page_pipeline.generate_image",
        fake_illustration
    )

    return calls


# ==========================================
# Single-Page Processing Tests
# ==========================================


def test_complete_page_pipeline(
    tmp_path,
    pipeline_calls
):

    page = make_pipeline_page(tmp_path)

    context = ContextManager()

    references = CharacterReferenceManager(
        tmp_path / "character_references"
    )

    result = process_page(
        page,
        context,
        references,
        tmp_path
    )

    assert result.status == "completed"

    assert result.page_number == 1

    assert result.original_page_path == (
        page.original_page_path
    )

    assert is_valid_png(
        result.illustration_path
    )

    assert len(pipeline_calls["analysis"]) == 1

    assert len(pipeline_calls["portraits"]) == 1

    assert len(pipeline_calls["illustrations"]) == 1

    prompt, images = (
        pipeline_calls["illustrations"][0]
    )

    assert len(images) == 1

    assert "Reference image 0 depicts Alex" in prompt

    assert "cross-hatching" in prompt

    # End-of-page appearance must not enter the illustration.
    assert "Blue uniform".lower() in prompt.lower()

    assert "Red spacesuit" not in prompt

    assert "Red spacesuit" not in (
        pipeline_calls["portraits"][0]
    )

    snapshot = context.snapshot()

    assert snapshot["through_page"] == 1

    assert snapshot["characters"][0]["appearance"] == (
        "Red spacesuit"
    )

    stored_analysis = PageAnalysis.model_validate(
        load_json(
            tmp_path / "analysis" / "page_001.json"
        )["analysis"]
    )

    expected = make_page_analysis().model_dump()
    expected["scene"]["selected_excerpt"] = page.text
    assert stored_analysis.model_dump() == expected


def test_sequential_pipeline_context(
    tmp_path,
    pipeline_calls
):

    context = ContextManager()

    references = CharacterReferenceManager(
        tmp_path / "character_references"
    )

    first = make_pipeline_page(
        tmp_path,
        page_number=1,
        text="Alex entered the spaceship."
    )

    second = make_pipeline_page(
        tmp_path,
        page_number=2,
        text="Alex discovered an alien artifact."
    )

    for page in (first, second):

        result = process_page(
            page,
            context,
            references,
            tmp_path
        )

        assert result.status == "completed"

    assert len(pipeline_calls["analysis"]) == 2

    assert len(pipeline_calls["portraits"]) == 1

    assert len(pipeline_calls["illustrations"]) == 2

    first_analysis = pipeline_calls["analysis"][0]

    second_analysis = pipeline_calls["analysis"][1]

    assert "alien artifact" not in json.dumps(
        first_analysis
    )

    assert second_analysis["previous_context"][
        "through_page"
    ] == 1

    assert second_analysis["previous_context"][
        "previous_page"
    ] == first.text

    assert context.snapshot()["through_page"] == 2


def test_deterministically_skipped_page(
    tmp_path,
    pipeline_calls
):

    context = ContextManager()

    context.advance(
        1,
        "Earlier narrative.",
        make_memory_update()
    )

    page = make_pipeline_page(
        tmp_path,
        page_number=2,
        text="",
        skip_reason="No extractable text"
    )

    references = CharacterReferenceManager(
        tmp_path / "character_references"
    )

    result = process_page(
        page,
        context,
        references,
        tmp_path
    )

    assert result.status == "skipped"

    assert result.illustration_path is None

    assert not any(pipeline_calls.values())

    snapshot = context.snapshot()

    assert snapshot["through_page"] == 2

    assert snapshot["previous_page"] == (
        "Earlier narrative."
    )


@pytest.mark.parametrize(
    "has_narrative",
    [True, False]
)
def test_llm_skipped_page(
    tmp_path,
    pipeline_calls,
    monkeypatch,
    has_narrative
):

    memory = (
        make_memory_update(
            summary="Important narrative information."
        )
        if has_narrative
        else None
    )

    analysis = PageAnalysis(
        scene=None,
        memory_update=memory,
        skip_reason="No meaningful visual scene"
    )

    def fake_generate_json(prompt, schema):

        pipeline_calls["analysis"].append(prompt)

        return analysis.model_dump(exclude={"frame_time", "object_coverage", "issues"})

    monkeypatch.setattr(
        "src.scene_analyzer.generate_json",
        fake_generate_json
    )

    page = make_pipeline_page(tmp_path)

    context = ContextManager()

    references = CharacterReferenceManager(
        tmp_path / "character_references"
    )

    result = process_page(
        page,
        context,
        references,
        tmp_path
    )

    assert result.status == "skipped"

    assert result.illustration_path is None

    assert len(pipeline_calls["analysis"]) == 1

    assert pipeline_calls["portraits"] == []

    assert pipeline_calls["illustrations"] == []

    snapshot = context.snapshot()

    assert snapshot["through_page"] == 1

    assert snapshot["summary"] == (
        memory.summary if memory else ""
    )

    assert snapshot["previous_page"] == (
        page.text if has_narrative else ""
    )


@pytest.mark.parametrize(
    "failure_stage",
    [
        "analysis",
        "analysis_storage",
        "portrait",
        "illustration",
        "illustration_storage"
    ]
)
def test_pipeline_failure_preserves_context(
    tmp_path,
    pipeline_calls,
    monkeypatch,
    failure_stage
):

    targets = {
        "analysis":
            "src.scene_analyzer.generate_json",

        "analysis_storage":
            "src.page_pipeline.save_json",

        "portrait":
            "src.character_references.generate_image",

        "illustration":
            "src.page_pipeline.generate_image",

        "illustration_storage":
            "src.page_pipeline.save_image"
    }

    def fail_operation(*args, **kwargs):

        raise RuntimeError(
            "Simulated processing failure"
        )

    monkeypatch.setattr(
        targets[failure_stage],
        fail_operation
    )

    context = ContextManager()

    before = context.snapshot()

    references = CharacterReferenceManager(
        tmp_path / "character_references"
    )

    page = make_pipeline_page(tmp_path)

    with pytest.raises(
        RuntimeError,
        match="Simulated processing failure"
    ):

        process_page(
            page,
            context,
            references,
            tmp_path
        )

    assert context.snapshot() == before

    assert not (
        tmp_path
        / "illustrations"
        / "page_001.png"
    ).exists()

    analysis_path = (
        tmp_path
        / "analysis"
        / "page_001.json"
    )

    assert analysis_path.exists() == (
        failure_stage not in {
            "analysis",
            "analysis_storage"
        }
    )

    if failure_stage in {
        "analysis",
        "analysis_storage"
    }:

        assert pipeline_calls["portraits"] == []

        assert pipeline_calls["illustrations"] == []


def test_pipeline_rejects_out_of_order_page(
    tmp_path,
    pipeline_calls
):

    context = ContextManager()

    references = CharacterReferenceManager(
        tmp_path / "character_references"
    )

    page = make_pipeline_page(
        tmp_path,
        page_number=2
    )

    with pytest.raises(
        ValueError,
        match="Expected page 1"
    ):

        process_page(
            page,
            context,
            references,
            tmp_path
        )

    assert not any(pipeline_calls.values())

    assert context.snapshot()["through_page"] == 0

def create_book_pipeline_pdf(path, texts):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with pymupdf.open() as document:

        for text in texts:

            page = document.new_page()

            if text:

                page.insert_text(
                    (72, 72),
                    text
                )

        document.save(path)

    return path

def test_book_pipeline_rejects_reprocessing(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    first = process_book(
        pdf_path,
        storage_root
    )

    assert first.is_complete

    counts_before = {
        key: len(value)
        for key, value in pipeline_calls.items()
    }

    with pytest.raises(
        ValueError,
        match="Existing checkpoint"
    ):

        process_book(
            pdf_path,
            storage_root,
            resume=False
        )

    counts_after = {
        key: len(value)
        for key, value in pipeline_calls.items()
    }

    assert counts_after == counts_before


# ==========================================
# Checkpointing and Resumable Processing Tests
# ==========================================


def test_resume_completed_book(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        [
            "Alex entered the spaceship.",
            None,
            "Alex opened the door."
        ]
    )

    storage_root = tmp_path / "storage"

    first = process_book(
        pdf_path,
        storage_root
    )

    counts = {
        key: len(value)
        for key, value in pipeline_calls.items()
    }

    second = process_book(
        pdf_path,
        storage_root
    )

    assert first == second

    assert second.is_complete

    assert {
        key: len(value)
        for key, value in pipeline_calls.items()
    } == counts

    book_dir = get_book_directory(
        storage_root,
        first.book_id
    )

    checkpoint = load_json(
        book_dir / "checkpoint.json"
    )

    assert checkpoint["context"]["through_page"] == 3

    assert len(checkpoint["result"]["pages"]) == 3


@pytest.mark.parametrize(
    "failure_stage",
    ["portrait", "illustration"]
)
def test_resume_failed_stage(
    tmp_path,
    pipeline_calls,
    monkeypatch,
    failure_stage
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    targets = {
        "portrait":
            "src.character_references.generate_image",

        "illustration":
            "src.page_pipeline.generate_image"
    }

    def fail_generation(*args, **kwargs):

        raise RuntimeError(
            "Simulated API failure"
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            targets[failure_stage],
            fail_generation
        )

        first = process_book(
            pdf_path,
            storage_root
        )

    assert first.failed_pages == 1

    assert first.processed_pages == 0

    assert len(pipeline_calls["analysis"]) == 1

    second = process_book(
        pdf_path,
        storage_root
    )

    assert second.is_complete

    assert second.failed_pages == 0

    # Successful analysis must not be repeated.
    assert len(pipeline_calls["analysis"]) == 1

    assert len(pipeline_calls["portraits"]) == 1

    assert len(pipeline_calls["illustrations"]) == 1


def test_resume_after_second_page_failure(
    tmp_path,
    pipeline_calls,
    monkeypatch
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        [
            "Alex entered the spaceship.",
            "Alex opened the door.",
            "Alex discovered an alien artifact."
        ]
    )

    storage_root = tmp_path / "storage"

    original_generate = page_pipeline.generate_image

    attempts = []

    def fail_second(
        prompt,
        *,
        reference_images=()
    ):

        attempts.append(prompt)

        if len(attempts) == 2:

            raise RuntimeError(
                "Simulated interruption"
            )

        return original_generate(
            prompt,
            reference_images=reference_images
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.page_pipeline.generate_image",
            fail_second
        )

        first = process_book(
            pdf_path,
            storage_root
        )

    assert first.completed_pages == 1

    assert first.failed_pages == 1

    assert len(pipeline_calls["analysis"]) == 2

    second = process_book(
        pdf_path,
        storage_root
    )

    assert second.is_complete

    assert second.completed_pages == 3

    assert second.failed_pages == 0

    assert len(pipeline_calls["analysis"]) == 3

    assert len(pipeline_calls["illustrations"]) == 3

    assert len(pipeline_calls["portraits"]) == 1

    final_analysis = pipeline_calls["analysis"][-1]

    assert final_analysis["previous_context"][
        "through_page"
    ] == 2

    assert final_analysis["previous_context"][
        "previous_page"
    ] == "Alex opened the door."


def test_resume_after_checkpoint_write_failure(
    tmp_path,
    pipeline_calls,
    monkeypatch
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    writes = []

    def fail_second_write(data, path):

        writes.append(path)

        if len(writes) == 2:

            raise OSError(
                "Simulated checkpoint write failure"
            )

        save_json(data, path)

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.pipeline.save_json",
            fail_second_write
        )

        with pytest.raises(
            OSError,
            match="Simulated checkpoint write failure"
        ):

            process_book(
                pdf_path,
                storage_root
            )

    assert len(pipeline_calls["analysis"]) == 1

    assert len(pipeline_calls["portraits"]) == 1

    assert len(pipeline_calls["illustrations"]) == 1

    book_dir = get_book_directory(
        storage_root,
        get_book_id(pdf_path)
    )

    checkpoint = load_json(
        book_dir / "checkpoint.json"
    )

    assert checkpoint["context"]["through_page"] == 0

    assert is_valid_png(
        book_dir
        / "illustrations"
        / "page_001.png"
    )

    result = process_book(
        pdf_path,
        storage_root
    )

    assert result.is_complete

    # No successful AI operation should be repeated.
    assert len(pipeline_calls["analysis"]) == 1

    assert len(pipeline_calls["portraits"]) == 1

    assert len(pipeline_calls["illustrations"]) == 1


def test_resume_all_skipped_book(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        [None, "Chapter 1", None]
    )

    storage_root = tmp_path / "storage"

    first = process_book(
        pdf_path,
        storage_root
    )

    second = process_book(
        pdf_path,
        storage_root
    )

    assert first == second

    assert second.is_complete

    assert second.skipped_pages == 3

    assert not any(pipeline_calls.values())


@pytest.mark.parametrize("change", ["settings", "recipe", "model", "endpoint"])
def test_checkpoint_configuration_mismatch(
    tmp_path,
    pipeline_calls,
    monkeypatch,
    change
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    process_book(
        pdf_path,
        storage_root
    )

    counts = {
        key: len(value)
        for key, value in pipeline_calls.items()
    }

    config = PipelineConfig()
    if change == "recipe":
        from src import pipeline

        monkeypatch.setattr(pipeline, "PIPELINE_RECIPE_VERSION", pipeline.PIPELINE_RECIPE_VERSION + 1)
    elif change == "model":
        monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    elif change == "endpoint":
        monkeypatch.setenv("GROQ_BASE_URL", "https://example.invalid")
    else:
        config = PipelineConfig(max_portraits=2)

    with pytest.raises(
        ValueError,
        match="configuration mismatch"
    ):

        process_book(
            pdf_path,
            storage_root,
            config=config
        )

    assert {
        key: len(value)
        for key, value in pipeline_calls.items()
    } == counts


@pytest.mark.parametrize(
    "damage",
    ["invalid_json", "wrong_position"]
)
def test_corrupt_book_checkpoint(
    tmp_path,
    pipeline_calls,
    damage
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    result = process_book(
        pdf_path,
        storage_root
    )

    book_dir = get_book_directory(
        storage_root,
        result.book_id
    )

    path = book_dir / "checkpoint.json"

    if damage == "invalid_json":

        path.write_text(
            "{invalid json",
            encoding="utf-8"
        )

    else:

        checkpoint = load_json(path)

        checkpoint["context"]["through_page"] = 10

        save_json(checkpoint, path)

    with pytest.raises(
        ValueError,
        match="Invalid book checkpoint"
    ):

        process_book(
            pdf_path,
            storage_root
        )

    assert len(pipeline_calls["analysis"]) == 1

    assert len(pipeline_calls["illustrations"]) == 1


def test_corrupted_completed_illustration(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    result = process_book(
        pdf_path,
        storage_root
    )

    image_path = Path(
        result.pages[0].illustration_path
    )

    image_path.write_bytes(
        b"Corrupted illustration"
    )

    with pytest.raises(
        ValueError,
        match="Completed illustration missing or corrupt"
    ):

        process_book(
            pdf_path,
            storage_root
        )

    assert len(pipeline_calls["analysis"]) == 1

    assert len(pipeline_calls["illustrations"]) == 1


def test_cached_analysis_input_mismatch(
    tmp_path,
    pipeline_calls,
    monkeypatch
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    def fail_generation(*args, **kwargs):

        raise RuntimeError(
            "Simulated API failure"
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.page_pipeline.generate_image",
            fail_generation
        )

        first = process_book(
            pdf_path,
            storage_root
        )

    book_dir = get_book_directory(
        storage_root,
        first.book_id
    )

    path = (
        book_dir
        / "analysis"
        / "page_001.json"
    )

    cached = load_json(path)

    cached["input_fingerprint"] = "0" * 64

    save_json(cached, path)

    second = process_book(
        pdf_path,
        storage_root
    )

    assert second.failed_pages == 1

    assert second.processed_pages == 0

    assert len(pipeline_calls["analysis"]) == 1

    assert pipeline_calls["illustrations"] == []


# ==========================================
# Remaining Book Orchestrator Tests
# ==========================================


def test_complete_book_pipeline(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        [
            "Alex entered the spaceship.",
            None,
            "Alex discovered an alien artifact."
        ]
    )

    result = process_book(
        pdf_path,
        tmp_path / "storage"
    )

    assert isinstance(result, BookResult)
    assert result.book_id == get_book_id(pdf_path)
    assert result.total_pages == 3
    assert result.completed_pages == 2
    assert result.skipped_pages == 1
    assert result.failed_pages == 0
    assert result.processed_pages == 3
    assert result.progress == 1.0
    assert result.is_complete

    assert [
        page.status for page in result.pages
    ] == ["completed", "skipped", "completed"]

    assert len(pipeline_calls["analysis"]) == 2
    assert len(pipeline_calls["portraits"]) == 1
    assert len(pipeline_calls["illustrations"]) == 2

    second_analysis = pipeline_calls["analysis"][1]

    assert second_analysis["previous_context"][
        "through_page"
    ] == 2

    assert second_analysis["previous_context"][
        "previous_page"
    ] == "Alex entered the spaceship."

    for page in result.pages:

        assert is_valid_png(page.original_page_path)

        if page.status == "completed":

            assert is_valid_png(page.illustration_path)

    assert result.pages[1].illustration_path is None


def test_book_pipeline_custom_configuration(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    result = process_book(
        pdf_path,
        storage_root,
        config=PipelineConfig(
            render_dpi=100,
            max_portraits=0
        )
    )

    assert result.is_complete
    assert pipeline_calls["portraits"] == []
    assert len(pipeline_calls["illustrations"]) == 1

    prompt, references = (
        pipeline_calls["illustrations"][0]
    )

    assert references == ()
    assert "cross-hatching" in prompt

    book_dir = get_book_directory(
        storage_root,
        result.book_id
    )

    cache = load_json(book_dir / "pages.json")

    assert cache["render_dpi"] == 100


def test_book_pipeline_all_skipped(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        [None, "Chapter 1", None]
    )

    result = process_book(
        pdf_path,
        tmp_path / "storage"
    )

    assert result.total_pages == 3
    assert result.completed_pages == 0
    assert result.skipped_pages == 3
    assert result.failed_pages == 0
    assert result.progress == 1.0
    assert result.is_complete

    assert not any(pipeline_calls.values())


def test_book_pipeline_stops_after_failure(
    tmp_path,
    pipeline_calls,
    monkeypatch
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        [
            "Alex entered the spaceship.",
            "Alex opened the door.",
            "Alex discovered the artifact."
        ]
    )

    storage_root = tmp_path / "storage"

    original_generate_image = (
        page_pipeline.generate_image
    )

    attempts = []

    def fail_second_illustration(
        prompt,
        *,
        reference_images=()
    ):

        attempts.append(prompt)

        if len(attempts) == 2:

            raise RuntimeError(
                "Simulated image generation failure"
            )

        return original_generate_image(
            prompt,
            reference_images=reference_images
        )

    monkeypatch.setattr(
        "src.page_pipeline.generate_image",
        fail_second_illustration
    )

    result = process_book(
        pdf_path,
        storage_root
    )

    assert result.total_pages == 3
    assert result.completed_pages == 1
    assert result.failed_pages == 1
    assert result.processed_pages == 1
    assert result.progress == pytest.approx(1 / 3)
    assert not result.is_complete

    assert [
        page.status for page in result.pages
    ] == ["completed", "failed"]

    assert result.pages[-1].page_number == 2

    assert result.pages[-1].message == (
        "Page processing failed: RuntimeError"
    )

    assert len(attempts) == 2
    assert len(pipeline_calls["analysis"]) == 2
    assert len(pipeline_calls["portraits"]) == 1

    book_dir = get_book_directory(
        storage_root,
        result.book_id
    )

    assert (
        book_dir / "illustrations" / "page_001.png"
    ).is_file()

    assert (
        book_dir / "analysis" / "page_002.json"
    ).is_file()

    assert not (
        book_dir / "analysis" / "page_003.json"
    ).exists()


@pytest.mark.parametrize(
    "directory",
    [
        "analysis",
        "illustrations",
        "character_references"
    ]
)
def test_existing_partial_processing_protection(
    tmp_path,
    pipeline_calls,
    directory
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    book = prepare_pages(
        pdf_path,
        storage_root
    )

    existing_directory = book.book_dir / directory

    existing_directory.mkdir()

    with pytest.raises(
        ValueError,
        match="Existing AI processing artifacts"
    ):

        process_book(
            pdf_path,
            storage_root
        )

    assert not any(pipeline_calls.values())


def test_book_pipeline_invalid_pdf(
    tmp_path,
    pipeline_calls
):

    with pytest.raises(FileNotFoundError):

        process_book(
            tmp_path / "missing.pdf",
            tmp_path / "storage"
        )

    assert not any(pipeline_calls.values())


def test_book_pipeline_memory_isolation(
    tmp_path,
    pipeline_calls
):

    first_pdf = create_book_pipeline_pdf(
        tmp_path / "first" / "novel.pdf",
        ["Alex entered the spaceship."]
    )

    second_pdf = create_book_pipeline_pdf(
        tmp_path / "second" / "novel.pdf",
        ["Alex entered the castle."]
    )

    storage_root = tmp_path / "storage"

    first = process_book(
        first_pdf,
        storage_root
    )

    second = process_book(
        second_pdf,
        storage_root
    )

    assert first.is_complete
    assert second.is_complete

    assert first.book_id != second.book_id

    assert len(pipeline_calls["analysis"]) == 2
    assert len(pipeline_calls["portraits"]) == 2

    for analysis in pipeline_calls["analysis"]:

        context = analysis["previous_context"]

        assert context["through_page"] == 0
        assert context["summary"] == ""
        assert context["characters"] == []

    assert (
        first.pages[0].illustration_path
        != second.pages[0].illustration_path
    )


# ==========================================
# Progress Reporting and Failure Tests
# ==========================================


def test_pipeline_progress_events(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        [
            "Alex entered the spaceship.",
            None,
            "Alex discovered an artifact."
        ]
    )

    events = []

    result = process_book(
        pdf_path,
        tmp_path / "storage",
        on_progress=events.append
    )

    assert result.is_complete

    assert all(
        isinstance(event, ProgressEvent)
        for event in events
    )

    assert events[0].stage == "book"
    assert events[0].status == "started"

    assert events[-1].stage == "book"
    assert events[-1].status == "completed"
    assert events[-1].progress == 1.0

    page_events = [
        event
        for event in events
        if event.stage == "page"
        and event.status in {"completed", "skipped"}
    ]

    assert [
        event.page_number
        for event in page_events
    ] == [1, 2, 3]

    assert [
        event.status
        for event in page_events
    ] == [
        "completed",
        "skipped",
        "completed"
    ]

    assert [
        event.processed_pages
        for event in page_events
    ] == [1, 2, 3]

    assert [
        event.progress
        for event in page_events
    ] == pytest.approx(
        [1 / 3, 2 / 3, 1.0]
    )

    elapsed = [
        event.elapsed_seconds
        for event in events
    ]

    assert elapsed == sorted(elapsed)

    for event in events:

        assert 0.0 <= event.progress <= 1.0

        if event.stage_seconds is not None:

            assert event.stage_seconds >= 0

    # Blank pages must not trigger AI processing.
    assert not any(
        event.page_number == 2
        and event.stage in {
            "analysis",
            "portraits",
            "illustration"
        }
        for event in events
    )

    # Verify illustration generation precedes
    # narrative memory and checkpoint commits.
    first_page_stages = [
        event.stage
        for event in events
        if event.page_number == 1
        and event.status == "completed"
    ]

    assert (
        first_page_stages.index("illustration")
        < first_page_stages.index("memory")
        < first_page_stages.index("checkpoint")
        < first_page_stages.index("page")
    )


def test_progress_reports_failure_stage(
    tmp_path,
    pipeline_calls,
    monkeypatch
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    events = []

    def fail_generation(*args, **kwargs):

        raise RuntimeError(
            "Simulated sensitive provider response"
        )

    monkeypatch.setattr(
        "src.page_pipeline.generate_image",
        fail_generation
    )

    result = process_book(
        pdf_path,
        tmp_path / "storage",
        on_progress=events.append
    )

    assert result.failed_pages == 1
    assert result.processed_pages == 0

    failed = result.pages[-1]

    assert failed.failure_stage == "illustration"
    assert failed.error_type == "RuntimeError"

    failed_events = [
        event
        for event in events
        if event.status == "failed"
    ]

    assert any(
        event.stage == "illustration"
        and event.error_type == "RuntimeError"
        for event in failed_events
    )

    assert events[-1].stage == "book"
    assert events[-1].status == "failed"

    assert "sensitive provider response" not in repr(events)

    assert "sensitive provider response" not in (
        result.model_dump_json()
    )

    book_dir = get_book_directory(
        tmp_path / "storage",
        result.book_id
    )

    checkpoint = load_json(
        book_dir / "checkpoint.json"
    )

    saved_failure = checkpoint["result"]["pages"][-1]

    assert saved_failure["failure_stage"] == (
        "illustration"
    )

    assert saved_failure["error_type"] == (
        "RuntimeError"
    )


def test_broken_progress_callback_isolated(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    callback_calls = []

    def broken_callback(event):

        callback_calls.append(event)

        raise RuntimeError(
            "Simulated frontend failure"
        )

    result = process_book(
        pdf_path,
        tmp_path / "storage",
        on_progress=broken_callback
    )

    assert result.is_complete

    # The broken callback is disabled after one failure.
    assert len(callback_calls) == 1

    assert len(pipeline_calls["analysis"]) == 1
    assert len(pipeline_calls["portraits"]) == 1
    assert len(pipeline_calls["illustrations"]) == 1


def test_progress_when_reusing_completed_book(
    tmp_path,
    pipeline_calls
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    storage_root = tmp_path / "storage"

    first = process_book(
        pdf_path,
        storage_root
    )

    counts_before = {
        key: len(value)
        for key, value in pipeline_calls.items()
    }

    events = []

    second = process_book(
        pdf_path,
        storage_root,
        on_progress=events.append
    )

    assert first == second

    assert second.is_complete

    assert any(
        event.stage == "book"
        and event.status == "reused"
        for event in events
    )

    assert not any(
        event.stage == "page"
        for event in events
    )

    assert events[-1].progress == 1.0

    assert {
        key: len(value)
        for key, value in pipeline_calls.items()
    } == counts_before


def test_progress_resumes_from_saved_position(
    tmp_path,
    pipeline_calls,
    monkeypatch
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        [
            "Alex entered the spaceship.",
            "Alex opened the door."
        ]
    )

    storage_root = tmp_path / "storage"

    original_generate = page_pipeline.generate_image

    attempts = []

    def fail_second(
        prompt,
        *,
        reference_images=()
    ):

        attempts.append(prompt)

        if len(attempts) == 2:

            raise RuntimeError(
                "Simulated generation failure"
            )

        return original_generate(
            prompt,
            reference_images=reference_images
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.page_pipeline.generate_image",
            fail_second
        )

        first = process_book(
            pdf_path,
            storage_root
        )

    assert first.processed_pages == 1
    assert first.failed_pages == 1

    events = []

    resumed = process_book(
        pdf_path,
        storage_root,
        on_progress=events.append
    )

    assert resumed.is_complete

    started_pages = [
        event
        for event in events
        if event.stage == "page"
        and event.status == "started"
    ]

    assert len(started_pages) == 1

    assert started_pages[0].page_number == 2

    assert started_pages[0].processed_pages == 1

    assert started_pages[0].progress == 0.5

    assert any(
        event.stage == "analysis"
        and event.status == "reused"
        for event in events
    )

    assert len(pipeline_calls["analysis"]) == 2

    assert events[-1].progress == 1.0


def test_checkpoint_failure_no_false_progress(
    tmp_path,
    pipeline_calls,
    monkeypatch
):

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "book.pdf",
        ["Alex entered the spaceship."]
    )

    events = []
    writes = []

    def fail_second_write(data, path):

        writes.append(path)

        if len(writes) == 2:

            raise OSError(
                "Simulated checkpoint storage failure"
            )

        save_json(data, path)

    monkeypatch.setattr(
        "src.pipeline.save_json",
        fail_second_write
    )

    with pytest.raises(
        OSError,
        match="Simulated checkpoint storage failure"
    ):

        process_book(
            pdf_path,
            tmp_path / "storage",
            on_progress=events.append
        )

    assert len(pipeline_calls["illustrations"]) == 1

    assert any(
        event.stage == "checkpoint"
        and event.status == "failed"
        for event in events
    )

    assert not any(
        event.stage == "page"
        and event.status == "completed"
        for event in events
    )

    assert all(
        event.processed_pages == 0
        for event in events
    )

    assert events[-1].stage == "book"
    assert events[-1].status == "failed"



# ==========================================
# Long-Book Scalability Tests
# ==========================================


@pytest.mark.parametrize("degrade", [False, True])
def test_long_book_300_pages(
    tmp_path,
    pipeline_calls,
    monkeypatch,
    degrade,
):

    total_pages = 300
    degraded_pages = {number for number in range(17, 300, 17) if number % 10} if degrade else set()

    texts = []

    for number in range(1, total_pages + 1):

        if number % 10 == 0 and number != 300:

            texts.append(None)

        elif number == 300:

            texts.append(
                "Page 300: Alex met Traveler 300 "
                "and saw Traveler 1."
            )

        else:

            texts.append(
                f"Page {number}: Alex met Traveler {number}."
            )

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "long_novel.pdf",
        texts
    )

    storage_root = tmp_path / "storage"

    # Simulate increasing narrative memory rather than
    # returning the same character on every page.
    def fake_long_book_analysis(prompt, schema):

        assert "holder_locations" in schema["required"]

        narrative = json.loads(
            prompt.rsplit("Narrative data:", 1)[1]
        )

        pipeline_calls["analysis"].append(narrative)

        current_page = narrative["current_page"]

        number = int(
            current_page.split(":")[0].split()[1]
        )

        traveler = Character(
            name=f"Traveler {number}",
            appearance=(
                "Distinct facial features, dark hair, "
                "embroidered cloak and weathered clothing. "
                "Recognizable individual appearance. "
            ) * 4
        )

        scene = make_portrait_scene()

        scene.characters.append(traveler)

        scene.visual_focus = (
            f"Alex meeting Traveler {number}"
        )

        update = make_memory_update(
            summary=f"Narrative through page {number}",
            characters=[
                Character(
                    name="Alex",
                    appearance="Black hair, blue uniform"
                ),
                traveler
            ]
        )

        data = PageAnalysis(
            scene=scene,
            memory_update=update,
            skip_reason=None,
            frame_time="main_timeline",
        ).model_dump()
        data["scene"]["selected_excerpt"] = current_page
        data["scene"]["frame_time"] = data.pop("frame_time")
        data.pop("object_coverage")
        data.pop("issues")
        data["holder_locations"] = []
        if number in degraded_pages:
            data["memory_update"]["objects"] = [{
                "name": f"Case {number}", "description": "", "holder": traveler.name,
                "location": "", "state": "", "excerpt": "A quote absent from the book.",
            }]
        return data

    monkeypatch.setattr(
        "src.scene_analyzer.generate_json",
        fake_long_book_analysis
    )

    events = []

    config = PipelineConfig(
        render_dpi=72,
        max_portraits=4
    )

    started_at = perf_counter()

    result = process_book(
        pdf_path,
        storage_root,
        config=config,
        on_progress=events.append
    )

    elapsed = perf_counter() - started_at

    # ==========================================
    # 1. Verify complete book processing
    # ==========================================

    assert result.total_pages == 300

    assert result.completed_pages == 271 - len(degraded_pages)

    assert result.skipped_pages == 29 + len(degraded_pages)

    assert result.failed_pages == 0

    assert result.processed_pages == 300

    assert result.is_complete

    assert result.progress == 1.0

    # ==========================================
    # 2. Verify API efficiency
    # ==========================================

    assert len(pipeline_calls["analysis"]) == 271

    assert len(pipeline_calls["illustrations"]) == 271 - len(degraded_pages)

    assert len(pipeline_calls["portraits"]) == 4

    for prompt, reference_images in (
        pipeline_calls["illustrations"]
    ):

        assert len(reference_images) <= 2

    # ==========================================
    # 3. Verify bounded narrative context
    # ==========================================

    context_sizes = []

    for narrative in pipeline_calls["analysis"]:

        context = narrative["previous_context"]

        serialized = json.dumps(
            context,
            ensure_ascii=False,
            separators=(",", ":")
        )

        context_sizes.append(len(serialized))

    assert max(context_sizes) <= MAX_CONTEXT_CHARS

    # ==========================================
    # 4. Verify retrieval of older characters
    # ==========================================

    final_context = pipeline_calls["analysis"][-1][
        "previous_context"
    ]

    assert final_context["through_page"] == 299

    assert any(
        character["name"] == "Traveler 1"
        for character in final_context["characters"]
    )

    # ==========================================
    # 5. Verify complete persistent memory
    # ==========================================

    book_dir = get_book_directory(
        storage_root,
        result.book_id
    )

    checkpoint_path = book_dir / "checkpoint.json"

    checkpoint = load_json(checkpoint_path)

    assert checkpoint["context"]["through_page"] == 300
    assert set(checkpoint["context"]["uncertain_objects"]) == {
        f"case {number}" for number in degraded_pages
    }

    characters = checkpoint["context"]["characters"]

    assert len(characters) == 272

    character_names = {
        character["name"]
        for character in characters
    }

    assert "Traveler 1" in character_names

    assert "Traveler 300" in character_names

    assert "Alex" in character_names

    full_memory_size = len(
        json.dumps(
            checkpoint["context"],
            ensure_ascii=False,
            separators=(",", ":")
        )
    )

    assert full_memory_size > MAX_CONTEXT_CHARS

    # ==========================================
    # 6. Verify generated files
    # ==========================================

    assert len(
        list((book_dir / "pages").glob("*.png"))
    ) == 300

    assert len(
        list((book_dir / "illustrations").glob("*.png"))
    ) == 271 - len(degraded_pages)

    assert len(
        list((book_dir / "analysis").glob("*.json"))
    ) == 271

    manifest = load_json(
        book_dir
        / "character_references"
        / "portraits.json"
    )

    assert len(manifest["portraits"]) == 4

    # ==========================================
    # 7. Verify progress reporting
    # ==========================================

    page_events = [
        event
        for event in events
        if event.stage == "page"
        and event.status in {"completed", "skipped"}
    ]

    assert [
        event.processed_pages
        for event in page_events
    ] == list(range(1, 301))

    assert events[-1].progress == 1.0

    # ==========================================
    # 8. Verify zero-cost completed book reuse
    # ==========================================

    counts_before = {
        key: len(value)
        for key, value in pipeline_calls.items()
    }

    reuse_started_at = perf_counter()

    reused = process_book(
        pdf_path,
        storage_root,
        config=config
    )

    reuse_elapsed = (
        perf_counter() - reuse_started_at
    )

    assert reused == result

    assert {
        key: len(value)
        for key, value in pipeline_calls.items()
    } == counts_before

    # ==========================================
    # 9. Collect performance measurements
    # ==========================================

    checkpoint_times = [
        event.stage_seconds
        for event in events
        if event.stage == "checkpoint"
        and event.status == "completed"
        and event.stage_seconds is not None
    ]

    preparation_time = sum(
        event.stage_seconds
        for event in events
        if event.stage == "preparation"
        and event.status == "completed"
        and event.stage_seconds is not None
    )

    storage_bytes = sum(
        path.stat().st_size
        for path in book_dir.rglob("*")
        if path.is_file()
    )

    print("\n========== 300-PAGE BENCHMARK ==========")

    print(f"Total pages: {result.total_pages}")

    print(f"Completed: {result.completed_pages}")

    print(f"Skipped: {result.skipped_pages}")

    print(f"Processing time: {elapsed:.3f} seconds")

    print(f"PDF preparation time: {preparation_time:.3f} seconds")

    print(f"Cached book reuse time: {reuse_elapsed:.3f} seconds")

    print(f"Average time per page: {elapsed / total_pages:.4f} seconds")

    print(f"Maximum active context: {max(context_sizes)} characters")

    print(f"Average active context: {sum(context_sizes) / len(context_sizes):.0f} characters")

    print(f"Complete memory size: {full_memory_size} characters")

    print(f"Remembered characters: {len(characters)}")

    print(f"Portrait allocations: {len(manifest['portraits'])}")

    print(f"Checkpoint writes: {len(checkpoint_times)}")

    print(f"Total checkpoint time: {sum(checkpoint_times):.3f} seconds")

    print(f"Average checkpoint time: {sum(checkpoint_times) / len(checkpoint_times):.4f} seconds")

    print(f"Final checkpoint size: {checkpoint_path.stat().st_size / 1024:.2f} KB")

    print(f"Total storage: {storage_bytes / (1024 * 1024):.2f} MB")

    print("Real AI API requests: 0")

    print("========================================\n")


def test_long_book_crash_recovery(
    tmp_path,
    pipeline_calls,
    monkeypatch
):

    total_pages = 100

    texts = [
        f"Alex explored room number {number}."
        for number in range(1, total_pages + 1)
    ]

    pdf_path = create_book_pipeline_pdf(
        tmp_path / "interrupted_novel.pdf",
        texts
    )

    storage_root = tmp_path / "storage"

    config = PipelineConfig(
        render_dpi=72,
        max_portraits=4
    )

    # Simulate an interruption after the page 41
    # illustration is saved but before checkpoint commit.
    def interrupt_checkpoint(data, path):

        if data["context"]["through_page"] == 41:

            raise KeyboardInterrupt(
                "Simulated unexpected interruption"
            )

        save_json(data, path)

    first_events = []

    with monkeypatch.context() as patch:

        patch.setattr(
            "src.pipeline.save_json",
            interrupt_checkpoint
        )

        with pytest.raises(KeyboardInterrupt):

            process_book(
                pdf_path,
                storage_root,
                config=config,
                on_progress=first_events.append
            )

    # ==========================================
    # 1. Verify persisted state after interruption
    # ==========================================

    book_dir = get_book_directory(
        storage_root,
        get_book_id(pdf_path)
    )

    checkpoint_path = book_dir / "checkpoint.json"

    checkpoint = load_json(checkpoint_path)

    assert checkpoint["context"]["through_page"] == 40

    assert len(checkpoint["result"]["pages"]) == 40

    assert len(pipeline_calls["analysis"]) == 41

    assert len(pipeline_calls["illustrations"]) == 41

    assert len(pipeline_calls["portraits"]) == 1

    assert is_valid_png(
        book_dir
        / "illustrations"
        / "page_041.png"
    )

    # Page 41 was not durably committed.
    assert max(
        event.processed_pages
        for event in first_events
    ) == 40

    # ==========================================
    # 2. Resume interrupted processing
    # ==========================================

    resumed_events = []

    started_at = perf_counter()

    result = process_book(
        pdf_path,
        storage_root,
        config=config,
        on_progress=resumed_events.append
    )

    resume_elapsed = (
        perf_counter() - started_at
    )

    assert result.is_complete

    assert result.completed_pages == 100

    assert result.failed_pages == 0

    assert result.progress == 1.0

    # ==========================================
    # 3. Verify no duplicated AI operations
    # ==========================================

    assert len(pipeline_calls["analysis"]) == 100

    assert len(pipeline_calls["illustrations"]) == 100

    assert len(pipeline_calls["portraits"]) == 1

    # ==========================================
    # 4. Verify resume progress
    # ==========================================

    started_pages = [
        event
        for event in resumed_events
        if event.stage == "page"
        and event.status == "started"
    ]

    assert started_pages[0].page_number == 41

    assert started_pages[0].processed_pages == 40

    assert started_pages[0].progress == 0.4

    assert len(started_pages) == 60

    assert any(
        event.page_number == 41
        and event.stage == "analysis"
        and event.status == "reused"
        for event in resumed_events
    )

    assert any(
        event.page_number == 41
        and event.stage == "illustration"
        and event.status == "reused"
        for event in resumed_events
    )

    # ==========================================
    # 5. Verify restored narrative continuity
    # ==========================================

    page_42_analysis = pipeline_calls["analysis"][41]

    assert page_42_analysis["previous_context"][
        "through_page"
    ] == 41

    assert page_42_analysis["previous_context"][
        "previous_page"
    ] == texts[40]

    checkpoint = load_json(checkpoint_path)

    assert checkpoint["context"]["through_page"] == 100

    assert checkpoint["context"]["previous_page"] == texts[-1]

    assert len(checkpoint["result"]["pages"]) == 100

    # ==========================================
    # 6. Verify completed book cache reuse
    # ==========================================

    counts_before = {
        key: len(value)
        for key, value in pipeline_calls.items()
    }

    assert process_book(
        pdf_path,
        storage_root,
        config=config
    ) == result

    assert {
        key: len(value)
        for key, value in pipeline_calls.items()
    } == counts_before

    print("\n========== CRASH RECOVERY BENCHMARK ==========")

    print("Total pages: 100")

    print("Interrupted at page: 41")

    print("Previously committed pages: 40")

    print("Saved pending illustration reused: Yes")

    print("Successful analysis requests repeated: 0")

    print("Successful illustration requests repeated: 0")

    print("Final completed pages: 100")

    print(f"Recovery and remaining processing time: {resume_elapsed:.3f} seconds")

    print("Total mocked analysis requests: 100")

    print("Total mocked illustration requests: 100")

    print("Total mocked portrait requests: 1")

    print("Real AI API requests: 0")

    print("==============================================\n")
