import os
import json
from dotenv import load_dotenv
from groq import Groq, BadRequestError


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
            response_format=response_format,
            max_completion_tokens= 4096
        )

    if not response.choices:
        raise RuntimeError("LLM returned no choices")

    choice = response.choices[0]

    if choice.finish_reason != "stop":

        usage = response.usage

        raise RuntimeError(
            f"LLM response was incomplete. "
            f"Finish reason: {choice.finish_reason}. "
            f"Token usage: {usage}"
        )

    content = choice.message.content

    if not content or not content.strip():
        raise RuntimeError("LLM returned an empty response")

    return content.strip()


def generate_text(prompt: str) -> str:
    """Generate an ordinary text response."""

    return _generate(prompt)



def generate_json(prompt: str, schema: dict) -> dict:
    """Generate a structured JSON response with bounded retry."""

    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "structured_response",
            "strict": True,
            "schema": schema
        }
    }

    max_attempts = 2

    for attempt in range(max_attempts):

        try:
            response = _generate(prompt, response_format)
            break

        except BadRequestError as error:

            try:
                error_code = error.response.json().get(
                    "error", {}
                ).get("code")

            except (ValueError, AttributeError):
                raise error

            if error_code != "json_validate_failed":
                raise

            if attempt == max_attempts - 1:
                raise RuntimeError(
                    "LLM schema validation failed "
                    "after multiple attempts"
                ) from None

            print(
                "LLM schema validation failed. Retrying..."
            )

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
