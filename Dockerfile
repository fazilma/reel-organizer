FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
COPY reelkb ./reelkb
COPY ingest ./ingest
COPY db ./db
RUN pip install --no-cache-dir .
CMD ["uvicorn", "reelkb.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
