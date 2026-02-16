# ═══════════════════════════════════════════════════════════════════
# Music Toolkit Web — Docker Image
# NVIDIA CUDA + Python + Node + FFmpeg + all audio tools
# ═══════════════════════════════════════════════════════════════════

# ── Stage 1: Build Svelte frontend ──
FROM node:22-slim AS frontend-builder
WORKDIR /build
COPY frontend/package.json frontend/svelte.config.js frontend/vite.config.js ./
RUN npm install
COPY frontend/src ./src
RUN npm run build

# ── Stage 2: Runtime ──
FROM nvidia/cuda:12.4.1-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1
ENV PATH="/usr/local/bin:$PATH"

# System packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip python3-venv \
    ffmpeg \
    libsndfile1 \
    libgomp1 \
    curl wget git unzip \
    fonts-liberation fonts-dejavu-core \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

# mp4decrypt (Bento4)
RUN ARCH=$(dpkg --print-architecture) && \
    if [ "$ARCH" = "amd64" ]; then \
        wget -q https://www.bok.net/Bento4/binaries/Bento4-SDK-1-6-0-641.x86_64-unknown-linux.zip -O /tmp/bento4.zip && \
        cd /tmp && unzip -q bento4.zip && \
        cp Bento4-SDK-1-6-0-641.x86_64-unknown-linux/bin/mp4decrypt /usr/local/bin/ && \
        rm -rf /tmp/bento4* ; \
    fi

WORKDIR /app

# Python dependencies
COPY backend/requirements.txt /app/requirements.txt
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt

# Backend code
COPY backend/ /app/backend/

# Frontend build artifacts
COPY --from=frontend-builder /build/build /app/frontend/build

# Data directories
RUN mkdir -p /data/output /data/work /data/cookies /models

ENV DATA_DIR=/data
ENV MODEL_CACHE=/models

EXPOSE 8000

CMD ["python3", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
