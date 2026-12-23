# Расшифровка на сервере. Собирать из корня скилла: docker build -f server/Dockerfile -t slovo .
FROM python:3.12-slim-bookworm
ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1 SLOVO_HOME=/data SLOVO_CACHE=/data/.cache/slovo HF_HOME=/data/.cache/hf
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/
RUN pip install -r /app/requirements.txt
COPY scripts /app/scripts
COPY assets /app/assets
CMD ["python", "/app/scripts/transcribe.py"]
