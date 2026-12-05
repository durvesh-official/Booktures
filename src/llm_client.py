import os
import json
from dotenv import load_dotenv
from groq import Groq


def _generate(
    prompt: str,
    response_format: dict | None = None
) -> str:
    """Internal function for hosted LLM communication."""

    if not prompt.strip():
        raise ValueError("Prompt cannot be empty")

    load_dotenv()

    api_key = os.getenv("GROQ_API_KEY")
    model = os.getenv("GROQ_MODEL")

    if not api_key or not api_key.strip():
        raise ValueError("GROQ_API_KEY is missing")

    if not model or not model.strip():
        raise ValueError("GROQ_MODEL is missing")

    with Groq(
        api_key=api_key,
        timeout=30.0
    ) as client:

        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            response_format=response_format
        )

    if not response.choices:
        raise RuntimeError("LLM returned no choices")

    choice = response.choices[0]

    if choice.finish_reason != "stop":
        raise RuntimeError("LLM response was incomplete")

    content = choice.message.content

    if not content or not content.strip():
        raise RuntimeError("LLM returned an empty response")

    return content.strip()


def generate_text(prompt: str) -> str:
    """Generate an ordinary text response."""

    return _generate(prompt)


def generate_json(prompt: str, schema: dict) -> dict:
    """Generate a structured JSON response."""

    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "structured_response",
            "strict": True,
            "schema": schema
        }
    }

    response = _generate(prompt, response_format)

    try:
        data = json.loads(response)

    except json.JSONDecodeError as error:
        raise RuntimeError(
            "LLM returned invalid JSON"
        ) from error

    if not isinstance(data, dict):
        raise RuntimeError(
            "Expected a JSON object"
        )

    return data