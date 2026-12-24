"""Single-model HTTP service. Admission happens before multipart parsing."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from secrets import compare_digest
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.concurrency import run_in_threadpool

from engine import AudioTooLong, Engine, InvalidAudio


def positive(name, default):
    value = int(os.getenv(name, default))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


class Admission:
    def __init__(self, app, key, limit, capacity):
        self.app, self.key, self.limit, self.capacity = app, key, limit, capacity
        self.active = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        headers = Request(scope).headers

        async def reject(code, detail, headers=None):
            await JSONResponse({"detail": detail}, code, headers=headers)(
                scope, receive, send
            )

        if self.key and not compare_digest(
            headers.get("x-api-key", "").encode(), self.key
        ):
            return await reject(401, "Invalid or missing X-API-Key")
        length = headers.get("content-length", "")
        if (
            not length.isascii()
            or not length.isdecimal()
            or len(length) > 19
            or "transfer-encoding" in headers
        ):
            return await reject(411, "Send a fixed Content-Length")
        if int(length) > self.limit:
            return await reject(413, "Request exceeds upload limit")
        if self.active >= self.capacity:
            return await reject(
                429, "All transcription slots are busy", {"Retry-After": "5"}
            )
        self.active += 1
        try:
            await self.app(scope, receive, send)
        finally:
            self.active -= 1


def create_app(factory=Engine):
    key = os.getenv("API_KEY", "").strip()
    seconds = positive("MAX_SECONDS", 1800)

    @asynccontextmanager
    async def lifespan(app):
        if not key and os.getenv("ALLOW_ANONYMOUS") != "1":
            raise RuntimeError(
                "Set API_KEY or explicitly enable ALLOW_ANONYMOUS=1 for local use"
            )
        app.state.engine = await run_in_threadpool(factory)
        try:
            yield
        finally:
            del app.state.engine

    app = FastAPI(title="Whisper on RunPod", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        Admission,
        key=key.encode(),
        limit=positive("MAX_UPLOAD_MB", 25) * 1024**2,
        capacity=positive("MAX_CONCURRENT", 1),
    )

    @app.get("/", include_in_schema=False)
    def studio():
        return FileResponse(
            Path(__file__).with_name("index.html"),
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/health")
    async def health():
        return {"status": "ready"}

    @app.post(
        "/transcribe/",
        openapi_extra={"security": [{"ApiKey": []}]},
        responses={
            200: {
                "content": {
                    "text/plain": {},
                    "text/vtt": {},
                    "application/x-subrip": {},
                }
            }
        },
    )
    async def transcribe(
        file: Annotated[UploadFile, File()],
        language: str | None = Form(None, pattern="^[a-z]{2,3}$"),
        task: Literal["transcribe", "translate"] = Form("transcribe"),
        response_format: Literal["json", "verbose_json", "txt", "srt", "vtt"] = Form(
            "json"
        ),
    ):
        """Upload audio. Translation always targets English. Set X-API-Key via Authorize."""
        try:
            result = await run_in_threadpool(
                app.state.engine, file.file, seconds, language, task
            )
        except InvalidAudio:
            raise HTTPException(422, "Unable to decode an audio stream") from None
        except AudioTooLong:
            raise HTTPException(413, "Decoded audio exceeds duration limit") from None
        except ValueError:
            raise HTTPException(422, "Check language and model settings") from None
        if response_format == "verbose_json":
            return {
                "text": result.text,
                "language": result.language,
                "duration": result.duration,
                "segments": result.segments,
            }
        if response_format == "txt":
            return PlainTextResponse(result.text)
        if response_format in ("srt", "vtt"):
            vtt = response_format == "vtt"
            return PlainTextResponse(
                result.subtitles(vtt),
                media_type="text/vtt" if vtt else "application/x-subrip",
            )
        return {"text": result.text}

    app.openapi().setdefault("components", {}).setdefault("securitySchemes", {})[
        "ApiKey"
    ] = {"type": "apiKey", "in": "header", "name": "X-API-Key"}
    return app


app = create_app()
