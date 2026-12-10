import json
from io import BytesIO
import wave

import httpx
from openai import OpenAI
from starlette.testclient import TestClient

from src.api import report_audio


def test_report_audio_returns_wav_from_ollama(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_V1_BASE", "https://ollama.example/v1")
    monkeypatch.setenv("OLLAMA_API_KEY", "fixture")
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x00\x00" * 8)
    expected_audio = buffer.getvalue()

    def speech(request):
        assert request.url.path == "/v1/audio/speech"
        assert request.headers["Authorization"] == "Bearer fixture"
        assert json.loads(request.content) == {
            "model": "phonon",
            "voice": report_audio.SPEECH_VOICE,
            "input": "Scouting report, by Vin Scully AI. A fastball analysis.",
            "response_format": "wav",
        }
        return httpx.Response(200, content=expected_audio, headers={"Content-Type": "audio/wav"})

    transport = httpx.MockTransport(speech)
    monkeypatch.setattr(
        report_audio, "OpenAI",
        lambda **kwargs: OpenAI(http_client=httpx.Client(transport=transport), **kwargs),
    )

    with TestClient(report_audio.app) as client:
        response = client.post("/report-audio", json={
            "title": "Scouting report",
            "summary": "A fastball analysis.",
        })

    assert response.status_code == 200
    assert response.headers["Content-Type"] == "audio/wav"
    assert response.headers["X-Speech-Model"] == "phonon"
    assert response.content == expected_audio


def test_report_audio_requires_nonempty_report_and_speech_configuration(monkeypatch):
    monkeypatch.delenv("OLLAMA_API_V1_BASE", raising=False)
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    with TestClient(report_audio.app) as client:
        assert client.post("/report-audio", json={"title": "Report", "summary": " "}).status_code == 400
        assert client.post("/report-audio", json={"title": "Report", "summary": "Stats"}).status_code == 503
