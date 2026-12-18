from unittest.mock import patch

import pytest

from src import llm_client


def test_optional_groq_pacing(monkeypatch):
    monkeypatch.setenv("GROQ_MIN_REQUEST_INTERVAL_SECONDS", "65")
    monkeypatch.setattr(llm_client, "_last_request_started", None)
    with patch.object(llm_client, "monotonic", side_effect=[10, 20, 75]), patch.object(llm_client, "sleep") as sleeper:
        llm_client._pace_request()
        llm_client._pace_request()
    sleeper.assert_called_once_with(55)


@pytest.mark.parametrize("value", ["-1", "nan", "301"])
def test_invalid_groq_pacing(monkeypatch, value):
    monkeypatch.setenv("GROQ_MIN_REQUEST_INTERVAL_SECONDS", value)
    with pytest.raises(ValueError):
        llm_client._pace_request()
