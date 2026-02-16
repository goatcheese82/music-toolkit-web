# 🎤 Music Toolkit Web

A self-hosted web application for karaoke generation, stem separation, and Apple Music downloading. Built with FastAPI + SvelteKit, containerized with Docker for easy Unraid deployment.

## Features

- **Karaoke Generator** — Paste Apple Music URLs → auto-download, AI vocal separation (BS-RoFormer), word-level lyrics alignment (stable-ts/Whisper), and MP4 video rendering with karaoke highlighting
- **Stem Separation** — Upload any audio file → separate vocals/instrumentals using state-of-the-art AI models (BS-RoFormer 12.97 SDR)
- **Apple Music Downloader** — Download songs, albums, playlists with synced lyrics in multiple codecs
- **Lyrics Editor** — Edit lyrics before alignment with find & replace
- **Real-time Logs** — WebSocket-powered live progress and log streaming
- **File Manager** — Browse and download all output files

## Quick Start

### Prerequisites

- Docker & Docker Compose
- NVIDIA GPU with drivers installed
- [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html)

### 1. Deploy on Unraid

You only need the `docker-compose.yml` — no cloning or building required:

```bash
mkdir music-toolkit && cd music-toolkit
mkdir -p data/{output,cookies,models,work}

# Download just the compose file
curl -O https://raw.githubusercontent.com/YOUR_GITHUB_USERNAME/music-toolkit-web/main/docker-compose.yml

# Edit the image name to match your repo
nano docker-compose.yml

# Start it
docker compose up -d
```

Or if you prefer to build from source:

```bash
git clone https://github.com/YOUR_GITHUB_USERNAME/music-toolkit-web.git
cd music-toolkit-web
mkdir -p data/{output,cookies,models,work}
# Uncomment "build: ." and comment out "image:" in docker-compose.yml
docker compose up -d --build
```

### 2. Add your Apple Music cookies

Export cookies from your browser while logged into [music.apple.com](https://music.apple.com) using a cookie export extension (Netscape format).

Place the file at:
```
data/cookies/cookies.txt
```

### 3. Access the UI

Open your browser to:
```
http://<your-server-ip>:8000
```

## Architecture

```
┌─────────────────────────────────────────────┐
│  Browser (SvelteKit SPA)                    │
│  ┌──────┐ ┌──────────┐ ┌────────┐ ┌─────┐ │
│  │Karaoke│ │ Download │ │Separate│ │Files│ │
│  └──┬───┘ └────┬─────┘ └───┬────┘ └──┬──┘ │
│     └──────────┴───────────┴─────────┘     │
│                REST + WebSocket             │
└────────────────────┬────────────────────────┘
                     │
┌────────────────────┴────────────────────────┐
│  FastAPI Backend (Python)                    │
│  ┌─────────┐ ┌───────────┐ ┌────────────┐  │
│  │  gamdl   │ │audio-sep  │ │ stable-ts  │  │
│  │(download)│ │(BS-RoForm)│ │ (whisper)  │  │
│  └─────────┘ └───────────┘ └────────────┘  │
│  ┌─────────────────────────────────────┐    │
│  │           FFmpeg (render)           │    │
│  └─────────────────────────────────────┘    │
└─────────────────────────────────────────────┘
          │              │
    ┌─────┴─────┐  ┌─────┴─────┐
    │ NVIDIA GPU│  │   /data    │
    │ (CUDA)    │  │  (volumes) │
    └───────────┘  └───────────┘
```

## Volumes

| Path | Purpose |
|------|---------|
| `data/output` | Karaoke videos, separated stems, downloads |
| `data/cookies` | Apple Music cookies.txt |
| `data/models` | Cached AI models (auto-downloaded on first use) |
| `data/work` | Temporary processing files (auto-cleaned) |

## Configuration

All settings are configurable from the web UI. Key options:

- **Separation model**: BS-RoFormer (best), MelBand RoFormer, Demucs
- **Whisper model**: tiny → large-v3 (larger = better alignment, more VRAM)
- **Video resolution**: 720p → 4K
- **Colors**: Text, highlight, background (including chroma key)
- **Song codec**: AAC 256kbps, AAC-HE, ALAC (with wrapper)

## Development

```bash
# Backend
cd backend
pip install -r requirements.txt
python main.py

# Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

The Vite dev server proxies API requests to the backend at localhost:8000.

## Unraid Notes

- Ensure the NVIDIA plugin is installed and working
- Add as a Docker container via Compose Manager or manual docker-compose
- GPU passthrough requires `--runtime=nvidia` (handled by compose deploy section)
- Models are ~200MB-1GB each and cached in the models volume
