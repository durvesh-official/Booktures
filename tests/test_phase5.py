import base64
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image

from src.image_generator import generate_image
from src.storage_manager import save_image, save_json
from src.generate_illustrations import generate_illustrations


# ==========================================
# Reusable fixtures
# ==========================================

@pytest.fixture(autouse=True)
def configure_environment(monkeypatch):

    monkeypatch.setattr(
        "src.image_generator.load_dotenv",
        lambda: None
    )

    monkeypatch.setenv(
        "CLOUDFLARE_ACCOUNT_ID",
        "fake-account-id"
    )

    monkeypatch.setenv(
        "CLOUDFLARE_API_TOKEN",
        "fake-api-token"
    )

    def block_live_request(*args, **kwargs):
        pytest.fail("Unexpected live API request")

    monkeypatch.setattr(
        "src.image_generator.httpx.post",
        block_live_request
    )


@pytest.fixture
def sample_image():

    output = BytesIO()

    Image.new(
        "RGB",
        (64, 64),
        color="blue"
    ).save(output, format="PNG")

    return output.getvalue()


@pytest.fixture
def api_response(sample_image):

    return {
        "success": True,
        "result": {
            "image": base64.b64encode(
                sample_image
            ).decode("ascii")
        },
        "errors": [],
        "messages": []
    }


def mock_response(monkeypatch, status=200, **kwargs):

    monkeypatch.setattr(
        "src.image_generator.httpx.post",
        lambda *args, **options: httpx.Response(
            status,
            request=httpx.Request(
                "POST",
                "https://example.com"
            ),
            **kwargs
        )
    )


# ==========================================
# Image generation tests
# ==========================================

def test_successful_generation(monkeypatch, api_response):

    def fake_post(url, **kwargs):

        assert "@cf/black-forest-labs/flux-2-klein-4b" in url

        assert kwargs["headers"]["Authorization"] == (
            "Bearer fake-api-token"
        )

        assert kwargs["files"]["prompt"] == (
            None, "A mysterious castle"
        )

        return httpx.Response(
            200,
            json=api_response,
            request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(
        "src.image_generator.httpx.post",
        fake_post
    )

    result = generate_image("A mysterious castle")

    assert isinstance(result, bytes)

    with Image.open(BytesIO(result)) as image:

        assert image.format == "PNG"
        assert image.size == (64, 64)


@pytest.mark.parametrize("prompt", ["", "   ", None, 123])
def test_invalid_prompt(prompt):

    with pytest.raises(ValueError):
        generate_image(prompt)


@pytest.mark.parametrize(
    "variable",
    [
        "CLOUDFLARE_ACCOUNT_ID",
        "CLOUDFLARE_API_TOKEN"
    ]
)
def test_missing_credentials(monkeypatch, variable):

    monkeypatch.delenv(variable, raising=False)

    with pytest.raises(ValueError, match=variable):
        generate_image("A forest")


@pytest.mark.parametrize("status", [401, 429, 500])
def test_http_errors(monkeypatch, status):

    mock_response(monkeypatch, status, json={})

    with pytest.raises(RuntimeError, match=f"HTTP {status}"):
        generate_image("A forest")


def test_timeout(monkeypatch):

    def fake_post(*args, **kwargs):
        raise httpx.ReadTimeout("Request timed out")

    monkeypatch.setattr(
        "src.image_generator.httpx.post",
        fake_post
    )

    with pytest.raises(RuntimeError, match="timed out"):
        generate_image("A forest")


def test_network_error(monkeypatch):

    def fake_post(*args, **kwargs):
        raise httpx.ConnectError("Connection failed")

    monkeypatch.setattr(
        "src.image_generator.httpx.post",
        fake_post
    )

    with pytest.raises(RuntimeError, match="request failed"):
        generate_image("A forest")


# ==========================================
# API response validation tests
# ==========================================

def test_invalid_json(monkeypatch):

    mock_response(
        monkeypatch,
        content=b"Invalid JSON"
    )

    with pytest.raises(RuntimeError, match="invalid JSON"):
        generate_image("A forest")


def test_invalid_response_type(monkeypatch):

    mock_response(monkeypatch, json=[])

    with pytest.raises(RuntimeError):
        generate_image("A forest")


def test_api_failure(monkeypatch):

    mock_response(
        monkeypatch,
        json={
            "success": False,
            "errors": ["Generation failed"]
        }
    )

    with pytest.raises(RuntimeError, match="generation failed"):
        generate_image("A forest")


@pytest.mark.parametrize(
    "result",
    [
        None,
        {},
        {"image": ""},
        {"image": 123},
        {"image": "Invalid Base64!!!"}
    ]
)
def test_invalid_image_response(monkeypatch, result):

    mock_response(
        monkeypatch,
        json={
            "success": True,
            "result": result
        }
    )

    with pytest.raises(RuntimeError):
        generate_image("A forest")


def test_corrupted_image(monkeypatch):

    encoded = base64.b64encode(
        b"This is not an image"
    ).decode("ascii")

    mock_response(
        monkeypatch,
        json={
            "success": True,
            "result": {"image": encoded}
        }
    )

    with pytest.raises(RuntimeError, match="corrupted"):
        generate_image("A forest")


# ==========================================
# Image storage tests
# ==========================================

def test_save_image(tmp_path, sample_image):

    file_path = tmp_path / "illustrations" / "page_001.png"

    saved_path = save_image(sample_image, file_path)

    assert Path(saved_path) == file_path
    assert file_path.exists()
    assert file_path.read_bytes() == sample_image


# ==========================================
# Batch generation tests
# ==========================================

def test_generate_illustrations(
    monkeypatch,
    tmp_path,
    sample_image
):

    prompts = []

    def fake_generate_image(prompt):

        prompts.append(prompt)

        return sample_image

    monkeypatch.setattr(
        "src.generate_illustrations.generate_image",
        fake_generate_image
    )

    scenes = [
        {
            "page_number": 1,
            "prompt": "A dark forest"
        },
        {
            "page_number": 2,
            "prompt": "An ancient castle"
        }
    ]

    scenes_path = tmp_path / "scenes.json"
    output_dir = tmp_path / "illustrations"

    save_json(scenes, scenes_path)

    image_paths = generate_illustrations(
        scenes_path,
        output_dir
    )

    assert len(image_paths) == 2

    assert prompts == [
        "A dark forest",
        "An ancient castle"
    ]

    assert (output_dir / "page_001.png").exists()
    assert (output_dir / "page_002.png").exists()

    for path in image_paths:

        assert Path(path).read_bytes() == sample_image


def test_empty_scenes(tmp_path):

    scenes_path = tmp_path / "scenes.json"

    save_json([], scenes_path)

    result = generate_illustrations(
        scenes_path,
        tmp_path / "illustrations"
    )

    assert result == []



# ==========================================
# Visual reference conditioning tests
# ==========================================

def test_reference_image_generation(
    monkeypatch,
    api_response
):

    output = BytesIO()

    Image.new(
        "RGB",
        (1024, 768),
        color="green"
    ).save(output, format="PNG")

    reference = output.getvalue()

    def fake_post(url, **kwargs):

        fields = kwargs["files"]

        for index in range(2):

            filename, content, mime_type = fields[
                f"input_image_{index}"
            ]

            assert filename == f"reference_{index}.png"
            assert mime_type == "image/png"

            with Image.open(BytesIO(content)) as image:

                assert image.format == "PNG"
                assert image.size == (480, 360)

        assert "input_image_2" not in fields

        return httpx.Response(
            200,
            json=api_response,
            request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(
        "src.image_generator.httpx.post",
        fake_post
    )

    result = generate_image(
        "An illustrated forest",
        reference_images=(reference, reference)
    )

    assert isinstance(result, bytes)


def test_reference_limit(sample_image):

    with pytest.raises(ValueError, match="maximum"):

        generate_image(
            "A forest",
            reference_images=(sample_image,) * 5
        )


def test_invalid_reference_image():

    with pytest.raises(ValueError, match="corrupted"):

        generate_image(
            "A forest",
            reference_images=(b"Invalid image",)
        )


def test_empty_reference_image():

    with pytest.raises(ValueError, match="valid bytes"):

        generate_image(
            "A forest",
            reference_images=(b"",)
        )
