
import os
import base64
import binascii
from io import BytesIO

import httpx
from dotenv import load_dotenv
from PIL import Image


MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
WIDTH = 1024
HEIGHT = 1024
TIMEOUT = 90.0


def _get_credentials() -> tuple[str, str]:
    """Load and validate Cloudflare credentials."""

    load_dotenv()

    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.getenv("CLOUDFLARE_API_TOKEN")

    if not account_id or not account_id.strip():
        raise ValueError("CLOUDFLARE_ACCOUNT_ID is missing")

    if not api_token or not api_token.strip():
        raise ValueError("CLOUDFLARE_API_TOKEN is missing")

    return account_id.strip(), api_token.strip()


def _request_image(prompt: str) -> dict:
    """Send an image generation request to Cloudflare."""

    account_id, api_token = _get_credentials()

    url = (
        "https://api.cloudflare.com/client/v4/"
        f"accounts/{account_id}/ai/run/{MODEL}"
    )

    headers = {
        "Authorization": f"Bearer {api_token}"
    }

    fields = {
        "prompt": (None, prompt),
        "width": (None, str(WIDTH)),
        "height": (None, str(HEIGHT))
    }

    try:
        response = httpx.post(
            url,
            headers=headers,
            files=fields,
            timeout=TIMEOUT
        )

        response.raise_for_status()

    except httpx.TimeoutException as error:
        raise RuntimeError(
            "Cloudflare API request timed out"
        ) from error

    except httpx.HTTPStatusError as error:
        raise RuntimeError(
            f"Cloudflare API error: "
            f"HTTP {error.response.status_code}"
        ) from error

    except httpx.RequestError as error:
        raise RuntimeError(
            "Cloudflare API request failed"
        ) from error

    try:
        data = response.json()

    except ValueError as error:
        raise RuntimeError(
            "Cloudflare returned invalid JSON"
        ) from error

    if not isinstance(data, dict):
        raise RuntimeError("Invalid Cloudflare response")

    if data.get("success") is not True:
        raise RuntimeError(
            f"Image generation failed: {data.get('errors', [])}"
        )

    return data


def _decode_image(data: dict) -> bytes:
    """Extract and decode the Base64 image."""

    result = data.get("result")

    if not isinstance(result, dict):
        raise RuntimeError("Image result is missing")

    encoded_image = result.get("image")

    if not isinstance(encoded_image, str) or not encoded_image.strip():
        raise RuntimeError("Cloudflare returned an empty or invalid image")

    try:
        return base64.b64decode(
            encoded_image,
            validate=True
        )

    except (binascii.Error, ValueError) as error:
        raise RuntimeError(
            "Invalid Base64 image data"
        ) from error


def _process_image(image_bytes: bytes) -> bytes:
    """Validate the generated image and convert it to PNG."""

    try:
        with Image.open(BytesIO(image_bytes)) as image:

            image.load()

            output = BytesIO()

            image.convert("RGB").save(
                output,
                format="PNG"
            )

            return output.getvalue()

    except (OSError, ValueError) as error:
        raise RuntimeError(
            "Generated image is invalid or corrupted"
        ) from error


def generate_image(prompt: str) -> bytes:
    """Generate a validated PNG illustration from a visual prompt."""

    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt must be a non-empty string")

    data = _request_image(prompt.strip())

    image_bytes = _decode_image(data)

    return _process_image(image_bytes)
