FROM ghcr.io/astral-sh/uv:0.9.18 AS uv
FROM nvidia/cuda:12.3.2-cudnn9-runtime-ubuntu22.04
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HOME=/models \
    MODEL_SIZE=large-v3 DEVICE=cuda COMPUTE_TYPE=float16
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 10001 speech && install -d -o speech /models
WORKDIR /app
COPY requirements.txt .
RUN uv venv --python 3.12 /opt/venv && uv pip install --no-cache --python /opt/venv/bin/python -r requirements.txt
COPY serve.py engine.py index.html ./
USER speech
EXPOSE 8000
HEALTHCHECK --start-period=5m --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3)"
CMD ["uvicorn","serve:app","--host","0.0.0.0","--port","8000"]
