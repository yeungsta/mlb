"""Generate a WAV narration of a finished Vin AI report."""

import os

from openai import OpenAI, OpenAIError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

SPEECH_MODEL = "phonon"
SPEECH_VOICE = "The Thing Under the Stairs"


class ReportSpeechUnavailable(Exception):
    """The backend has no Ollama speech configuration."""


class ReportSpeechInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)


def synthesize_report(title: str, summary: str, *, voice: str = SPEECH_VOICE) -> bytes:
    base_url = os.getenv("OLLAMA_API_V1_BASE")
    api_key = os.getenv("OLLAMA_API_KEY")
    if not base_url or not api_key:
        raise ReportSpeechUnavailable

    with OpenAI(base_url=base_url, api_key=api_key, timeout=90) as client:
        with client.audio.speech.with_streaming_response.create(
            model=SPEECH_MODEL,
            voice=voice,
            input=f"{title}, by Vin Scully AI. {summary}",
            response_format="wav",
        ) as response:
            return response.read()


async def report_audio(request: Request) -> Response:
    try:
        report = ReportSpeechInput.model_validate_json(await request.body())
    except ValidationError:
        return JSONResponse({"error": "A report title and summary are required."}, status_code=400)

    try:
        wav = await run_in_threadpool(synthesize_report, report.title, report.summary)
    except ReportSpeechUnavailable:
        return JSONResponse({"error": "Report audio is unavailable on this server."}, status_code=503)
    except OpenAIError:
        return JSONResponse({"error": "The speech service could not create report audio."}, status_code=502)

    return Response(
        wav,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store", "X-Speech-Model": SPEECH_MODEL},
    )


app = Starlette(routes=[Route("/report-audio", report_audio, methods=["POST"])])
