import io
import os
import wave
from threading import Event, Thread

import pytest
from fastapi.testclient import TestClient

from engine import AudioTooLong, InvalidAudio, Transcript, decode
from serve import create_app


def wav():
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setparams((1, 2, 8000, 0, "NONE", ""))
        f.writeframes(bytes(32000))
    return data.getvalue()


def fake(source, seconds, language, task):
    assert source.read() == b"sample"
    return Transcript(
        language or "tr", 2.0, [{"start": 0.125, "end": 2, "text": " Merhaba"}]
    )


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("API_KEY", "test-key")
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    monkeypatch.setenv("MAX_CONCURRENT", "1")
    with TestClient(create_app(lambda: fake), headers={"X-API-Key": "test-key"}) as c:
        yield c


def post(c, content=b"sample", **fields):
    return c.post("/transcribe/", files={"file": ("voice.wav", content)}, data=fields)


def test_contract(client):
    assert client.get("/health").json() == {"status": "ready"}
    assert client.get("/").status_code == 200
    assert post(client).json() == {"text": "Merhaba"}
    result = post(client, language="en", response_format="verbose_json").json()
    assert result["language"] == "en" and result["segments"][0]["start"] == 0.125


@pytest.mark.parametrize(
    "fmt,expected",
    [
        ("srt", "00:00:00,125 --> 00:00:02,000"),
        ("vtt", "WEBVTT\n\n1\n00:00:00.125"),
        ("txt", "Merhaba"),
    ],
)
def test_formats(client, fmt, expected):
    assert expected in post(client, response_format=fmt).text


def test_limits(client):
    assert post(client, b"a" * 1048576).status_code == 413
    assert post(client, task="bad").status_code == 422
    assert post(client, response_format="html").status_code == 422
    client.headers.clear()
    assert post(client).status_code == 401


def test_closed_by_default(monkeypatch):
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("ALLOW_ANONYMOUS", raising=False)
    with (
        pytest.raises(RuntimeError, match="API_KEY"),
        TestClient(create_app(lambda: fake)),
    ):
        pass


def test_busy(client):
    started, release = Event(), Event()

    def block(*args):
        started.set()
        release.wait(5)
        return fake(*args)

    client.app.state.engine = block
    worker = Thread(target=post, args=(client,))
    worker.start()
    try:
        assert started.wait(3)
        assert post(client).status_code == 429
        assert client.get("/health").status_code == 200
    finally:
        release.set()
        worker.join()
    assert post(client).status_code == 200


def test_decoder():
    assert len(decode(io.BytesIO(wav()), 2)) == 32000
    with pytest.raises(AudioTooLong):
        decode(io.BytesIO(wav()), 1)
    with pytest.raises(InvalidAudio):
        decode(io.BytesIO(b"bad"), 2)


@pytest.mark.skipif(os.getenv("RUN_MODEL_TEST") != "1", reason="downloads tiny weights")
def test_cpu(monkeypatch):
    for k, v in {
        "MODEL_SIZE": "tiny",
        "DEVICE": "cpu",
        "COMPUTE_TYPE": "int8",
        "ALLOW_ANONYMOUS": "1",
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("API_KEY", raising=False)
    with TestClient(create_app()) as c:
        assert post(c, b"bad").status_code == 422
        assert post(c, wav(), language="tr").json() == {"text": ""}


def test_schema_and_chunked_upload(client):
    schema = client.get("/openapi.json").json()
    assert schema["components"]["securitySchemes"]["ApiKey"]["name"] == "X-API-Key"
    assert client.post("/transcribe/", content=iter([b"abc"])).status_code == 411


def test_subtitle_rounding():
    result = Transcript(
        "tr", 3601, [{"start": 59.9999, "end": 3600.001, "text": "Test"}]
    )
    assert result.subtitles() == "1\n00:01:00,000 --> 01:00:00,001\nTest\n\n"


def test_upload_cleanup_after_failure(client):
    opened = []

    def fail(source, *args):
        opened.append(source)
        raise AudioTooLong

    client.app.state.engine = fail
    assert post(client).status_code == 413
    assert opened[0].closed
    client.app.state.engine = fake
    assert post(client).status_code == 200
