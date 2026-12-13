"""Keep automated tests independent of local credentials and live providers."""

import httpx
import pytest

from src import image_generator, llm_client, pipeline


def _reject_http(*args, **kwargs):
    pytest.fail("Automated tests must mock external HTTP requests")


@pytest.hookimpl(tryfirst=True)
def pytest_sessionstart(session):
    # Install before collection, when test imports could otherwise make calls.
    patches = pytest.MonkeyPatch()
    session.config.add_cleanup(patches.undo)
    patches.setattr(httpx.HTTPTransport, "handle_request", _reject_http)
    patches.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _reject_http)


@pytest.fixture(autouse=True)
def isolate_ai_credentials(monkeypatch):
    for module in (image_generator, llm_client, pipeline):
        monkeypatch.setattr(module, "load_dotenv", lambda: None)

    for name in (
        "GROQ_API_KEY",
        "GROQ_MODEL",
        "GROQ_BASE_URL",
        "CLOUDFLARE_API_TOKEN",
        "CLOUDFLARE_ACCOUNT_ID",
    ):
        monkeypatch.delenv(name, raising=False)
