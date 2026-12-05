FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000 STUDIO_DATA_DIR=/var/lib/aniworld
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng libespeak1 ca-certificates curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements-cloudflare.txt ./
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements-cloudflare.txt
COPY app.py ./app.py
COPY vn_voice ./vn_voice
COPY static ./static
RUN mkdir -p /var/lib/aniworld
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
