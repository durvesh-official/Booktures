import os
import json
import logging
from time import perf_counter, monotonic, sleep
from threading import Lock
from math import isfinite

from dotenv import load_dotenv
from groq import APIError, BadRequestError, Groq


logger = logging.getLogger(__name__)
MAX_COMPLETION_TOKENS = 4096
STRUCTURED_MAX_ATTEMPTS = 2
_pacing_lock = Lock()
_last_request_started = None


def _pace_request() -> None:
    """Optionally space logical Groq calls across threads within one process."""
    global _last_request_started
    interval = float(os.getenv("GROQ_MIN_REQUEST_INTERVAL_SECONDS", "0"))
    if not isfinite(interval) or interval < 0 or interval > 300:
        raise ValueError("GROQ_MIN_REQUEST_INTERVAL_SECONDS must be between 0 and 300")
    if interval == 0:
        return
    with _pacing_lock:
        if _last_request_started is not None:
            sleep(max(0, interval - (monotonic() - _last_request_started)))
        _last_request_started = monotonic()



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

        _pace_request()
        started_at = perf_counter()
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                response_format=response_format,
                max_completion_tokens=MAX_COMPLETION_TOKENS,
            )
        except APIError as error:
            metrics = {
                "model": model,
                "wall_s": perf_counter() - started_at,
                "error_type": type(error).__name__,
            }
            logger.info(
                "Groq call failed model=%(model)s wall_s=%(wall_s).3f error_type=%(error_type)s",
                metrics, extra={"groq_request_metrics": metrics},
            )
            raise

    usage = response.usage
    metrics = {
        "model": model,
        "wall_s": perf_counter() - started_at,
        "finish": response.choices[0].finish_reason if response.choices else None,
        "prompt_tokens": getattr(usage, "prompt_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None),
        "reasoning_tokens": getattr(
            getattr(usage, "completion_tokens_details", None), "reasoning_tokens", None
        ),
        "queue_s": getattr(usage, "queue_time", None),
        "prompt_s": getattr(usage, "prompt_time", None),
        "completion_s": getattr(usage, "completion_time", None),
        "provider_total_s": getattr(usage, "total_time", None),
    }
    logger.info(
        "Groq call model=%(model)s wall_s=%(wall_s).3f finish=%(finish)s "
        "prompt_tokens=%(prompt_tokens)s completion_tokens=%(completion_tokens)s "
        "reasoning_tokens=%(reasoning_tokens)s queue_s=%(queue_s)s prompt_s=%(prompt_s)s "
        "completion_s=%(completion_s)s",
        metrics, extra={"groq_request_metrics": metrics},
    )

    if not response.choices:
        raise RuntimeError("LLM returned no choices")

    choice = response.choices[0]

    if choice.finish_reason != "stop":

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

    max_attempts = STRUCTURED_MAX_ATTEMPTS
    logger.info(
        "Groq structured request prompt_chars=%d schema_chars=%d max_attempts=%d "
        "max_completion_tokens=%d reasoning_effort=provider_default",
        len(prompt), len(json.dumps(schema, separators=(",", ":"))),
        max_attempts, MAX_COMPLETION_TOKENS,
    )

    for attempt in range(1, max_attempts + 1):

        try:
            response = _generate(prompt, response_format)

        except BadRequestError as error:

            try:
                error_code = error.response.json().get(
                    "error", {}
                ).get("code")

            except (ValueError, AttributeError):
                raise error

            if error_code != "json_validate_failed":
                raise

            logger.warning(
                "Groq schema validation failed attempt=%d max_attempts=%d",
                attempt, max_attempts,
                extra={"groq_schema_retry": attempt < max_attempts},
            )
            if attempt == max_attempts:
                raise RuntimeError(
                    "LLM schema validation failed "
                    "after multiple attempts"
                ) from None
            continue

        try:
            data = json.loads(response)

        except json.JSONDecodeError as error:
            raise RuntimeError("LLM returned invalid JSON") from error

        if not isinstance(data, dict):
            raise RuntimeError("Expected a JSON object")

        return data
