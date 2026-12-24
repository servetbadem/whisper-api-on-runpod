# Whisper API on RunPod

Self-hosted speech recognition for a single RunPod GPU or a local CPU. Upload a recording in the browser, download subtitles, or call the same endpoint from your application.

[![CI](https://github.com/servetbadem/whisper-api-on-runpod/actions/workflows/ci.yml/badge.svg)](https://github.com/servetbadem/whisper-api-on-runpod/actions/workflows/ci.yml)
[Quick start](#quick-start) · [HTTP API](#http-api) · [RunPod deployment](#runpod-deployment) · [Türkçe](docs/TR.md)

![Browser studio showing file upload, language, task and output options](docs/studio.png)

## Quick start

Use Python 3.12. The first launch downloads model weights from Hugging Face. On Windows, install the [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) if CTranslate2 cannot load its DLL.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
DEVICE=cpu COMPUTE_TYPE=int8 MODEL_SIZE=tiny python -m uvicorn serve:app
```

For a local browser demo without a key, omit the export and prefix the last command with `ALLOW_ANONYMOUS=1`. Keep this mode on loopback. For PowerShell see the [Windows guide](docs/TR.md).

Open [the studio](http://127.0.0.1:8000/) or [Swagger UI](http://127.0.0.1:8000/docs). Use the same key in the client and server. In Swagger, choose **Authorize**. To run the following examples in a second shell, set API_KEY to the same secret there.

## HTTP API

```bash
BASE_URL=http://127.0.0.1:8000
curl --fail-with-body "$BASE_URL/transcribe/" \
  -H "X-API-Key: $API_KEY" -F file=@meeting.wav -F language=tr
```

The original endpoint and default response shape are preserved. Example output for a Turkish greeting:

```json
{"text":"Merhaba dünya."}
```

To create subtitles with automatic language detection:

```bash
curl --fail "$BASE_URL/transcribe/" \
  -H "X-API-Key: $API_KEY" -F file=@meeting.mp3 \
  -F response_format=srt -o meeting.srt
```

| Multipart field | Accepted values |
| --- | --- |
| file | Required. A file containing an audio stream decodable by PyAV |
| language | Omit to detect, or supply a Whisper language code such as `tr` |
| task | `transcribe` (default) or `translate` to English with a compatible multilingual model |
| response_format | `json` (default), `verbose_json`, `txt`, `srt`, `vtt` |

`verbose_json` adds source language, duration in seconds and segments with start, end and text. Segment text may contain leading spaces. Silence can yield an empty transcript. Timestamps are model estimates. There is no speaker identification.

| HTTP | Next step |
| --- | --- |
| 401 | Check X-API-Key |
| 411 | Send a known Content-Length. Chunked uploads are unsupported |
| 413 | Shorten the audio or reduce the total multipart body size |
| 422 | Check media, field values and language |
| 429 | Wait for Retry-After and retry with backoff |

## RunPod deployment

This is a synchronous HTTP service for **RunPod Pods**. It has no persistent job queue. For long recordings, split the input to fit the timeout of your HTTP proxy.

1. Build and publish to a registry you control. Replace the registry path below.
   ```bash
   docker buildx build --platform linux/amd64 -t ghcr.io/YOUR_ACCOUNT/whisper-api:1.0 --push .
   ```
2. Create a GPU Pod with this image. Keep its default command. Configure a random `API_KEY` as a secret and expose HTTP port **8000**. Allow outbound access for the first model download.
3. Optionally point `HF_HOME` to a persistent directory writable by UID 10001. Size the GPU and volume for your chosen model.
4. Check `GET /health` for `{"status":"ready"}` after model initialization. Use `https://POD_ID-8000.proxy.runpod.net` as BASE_URL. See [RunPod HTTP ports](https://docs.runpod.io/pods/configuration/expose-ports).
5. Verify with a short known recording before sending a workload. Check GPU memory before increasing concurrency.

| Environment | Local | Docker |
| --- | --- | --- |
| MODEL_SIZE | small | large-v3 |
| DEVICE | auto | cuda |
| COMPUTE_TYPE | default | float16 |
| MAX_UPLOAD_MB | 25 MiB including multipart headers | same |
| MAX_SECONDS | 1800 decoded seconds | same |
| MAX_CONCURRENT | 1 request per process | same |
| API_KEY | required unless ALLOW_ANONYMOUS=1 | same |

### Operational boundaries

- One model per Uvicorn worker. Keep one worker per GPU to avoid duplicate weights. Busy requests are rejected before multipart parsing. Higher limits can increase memory use without increasing throughput.
- The studio, schema, docs and health endpoint are public. All POST requests require the configured key. Use HTTPS and restrict access at the proxy. Add rate limits and upload timeouts for shared deployments.
- FastAPI may spool uploads to temporary storage during a request. The service does not maintain an audio archive or transcript database. Review host, proxy and temporary storage policies before handling sensitive recordings.
- Migrating from the original version? Configure a key, send the header and choose `MODEL_SIZE=large-v3` for the large model locally. [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) runs with voice activity detection enabled. PyAV handles decoding without a separate FFmpeg executable. Output can differ from the original backend.

## Development

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m pytest -q
RUN_MODEL_TEST=1 python -m pytest -q
```

Default tests exercise the HTTP contract with a substitute engine and decode real WAV data. The opt-in CPU test loads the tiny model, checks malformed input and processes silence. It does not measure speech accuracy or GPU performance.

`serve.py` owns HTTP admission, lifecycle and response selection. `engine.py` converts audio to 16 kHz mono, runs recognition and formats subtitles. `index.html` is a standalone same-origin client with no frontend build step.
