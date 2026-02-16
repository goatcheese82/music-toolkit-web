#!/usr/bin/env python3
"""
Music Toolkit Web — FastAPI backend
Provides REST + WebSocket API for:
  - Stem separation (audio-separator / demucs)
  - Apple Music downloading (gamdl)
  - Word-level lyrics alignment (stable-ts)
  - One-click karaoke generation pipeline
"""

import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Music Toolkit", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Configuration ────────────────────────────────────────────────────────────

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
OUTPUT_DIR = DATA_DIR / "output"
WORK_DIR = DATA_DIR / "work"
COOKIES_DIR = DATA_DIR / "cookies"
MODEL_CACHE = Path(os.environ.get("MODEL_CACHE", "/models"))

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
WORK_DIR.mkdir(parents=True, exist_ok=True)
COOKIES_DIR.mkdir(parents=True, exist_ok=True)
MODEL_CACHE.mkdir(parents=True, exist_ok=True)

# Active jobs: job_id -> { task, status, logs, ... }
jobs: dict = {}


# ─── Helpers ──────────────────────────────────────────────────────────────────

class Job:
    def __init__(self, job_id: str, job_type: str):
        self.id = job_id
        self.type = job_type
        self.status = "running"
        self.progress = 0
        self.logs: list[str] = []
        self.result: dict = {}
        self.cancelled = False
        self.websockets: list[WebSocket] = []
        self._process: Optional[subprocess.Popen] = None

    async def log(self, msg: str):
        self.logs.append(msg)
        payload = json.dumps({"type": "log", "job_id": self.id, "msg": msg})
        for ws in list(self.websockets):
            try:
                await ws.send_text(payload)
            except Exception:
                self.websockets.remove(ws)

    async def set_progress(self, pct: float):
        self.progress = pct
        payload = json.dumps({"type": "progress", "job_id": self.id, "pct": pct})
        for ws in list(self.websockets):
            try:
                await ws.send_text(payload)
            except Exception:
                self.websockets.remove(ws)

    async def finish(self, ok: bool, msg: str, result: dict = None):
        self.status = "done" if ok else "error"
        self.result = result or {}
        self.result["message"] = msg
        payload = json.dumps({
            "type": "finished", "job_id": self.id,
            "ok": ok, "msg": msg, "result": self.result,
        })
        for ws in list(self.websockets):
            try:
                await ws.send_text(payload)
            except Exception:
                pass

    async def send_lyrics_edit(self, songs: list[dict]):
        """Notify frontend that lyrics are ready for editing."""
        payload = json.dumps({
            "type": "lyrics_ready", "job_id": self.id,
            "songs": songs,
        })
        for ws in list(self.websockets):
            try:
                await ws.send_text(payload)
            except Exception:
                pass

    async def run_cmd(self, cmd: list[str], env=None, cwd=None) -> bool:
        await self.log(f"$ {' '.join(cmd)}")
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env, cwd=cwd,
        )
        self._process = proc
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            if self.cancelled:
                proc.terminate()
                return False
            text = line.decode("utf-8", errors="replace").rstrip()
            await self.log(text)
            # Parse progress from tqdm-style output
            m = re.search(r'(\d+)%\|', text)
            if m:
                await self.set_progress(float(m.group(1)))
        await proc.wait()
        self._process = None
        return proc.returncode == 0

    def cancel(self):
        self.cancelled = True
        if self._process:
            try:
                self._process.terminate()
            except Exception:
                pass


def get_cookies_path() -> Optional[str]:
    """Find cookies file in the cookies directory."""
    for f in COOKIES_DIR.iterdir():
        if f.suffix == ".txt" and f.stat().st_size > 0:
            return str(f)
    return None


def get_env() -> dict:
    """Build environment with GPU settings."""
    env = os.environ.copy()
    return env


# ─── WebSocket ────────────────────────────────────────────────────────────────

@app.websocket("/ws/{job_id}")
async def websocket_endpoint(websocket: WebSocket, job_id: str):
    await websocket.accept()
    if job_id in jobs:
        job = jobs[job_id]
        job.websockets.append(websocket)
        # Send existing logs
        for line in job.logs:
            await websocket.send_text(
                json.dumps({"type": "log", "job_id": job_id, "msg": line}))
        await websocket.send_text(
            json.dumps({"type": "progress", "job_id": job_id, "pct": job.progress}))
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            if msg.get("type") == "lyrics_saved":
                # Frontend saved edited lyrics, resume the job
                if job_id in jobs:
                    jobs[job_id]._lyrics_event.set()
            elif msg.get("type") == "cancel":
                if job_id in jobs:
                    jobs[job_id].cancel()
    except WebSocketDisconnect:
        if job_id in jobs and websocket in jobs[job_id].websockets:
            jobs[job_id].websockets.remove(websocket)


# ─── REST API ─────────────────────────────────────────────────────────────────

@app.get("/api/status")
async def get_status():
    return {
        "cookies_found": get_cookies_path() is not None,
        "active_jobs": {
            jid: {"type": j.type, "status": j.status, "progress": j.progress}
            for jid, j in jobs.items()
        },
    }


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    if job_id not in jobs:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    j = jobs[job_id]
    return {
        "id": j.id, "type": j.type, "status": j.status,
        "progress": j.progress, "result": j.result,
        "log_count": len(j.logs),
    }


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: str):
    if job_id not in jobs:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    jobs[job_id].cancel()
    return {"ok": True}


@app.post("/api/upload/cookies")
async def upload_cookies(file: UploadFile = File(...)):
    dest = COOKIES_DIR / "cookies.txt"
    content = await file.read()
    dest.write_bytes(content)
    return {"ok": True, "path": str(dest)}


@app.get("/api/outputs")
async def list_outputs():
    files = []
    for f in sorted(OUTPUT_DIR.rglob("*")):
        if f.is_file():
            rel = f.relative_to(OUTPUT_DIR)
            files.append({
                "path": str(rel),
                "name": f.name,
                "size": f.stat().st_size,
                "is_video": f.suffix.lower() in (".mp4", ".mkv", ".webm"),
                "is_audio": f.suffix.lower() in (".m4a", ".mp3", ".wav", ".flac"),
                "is_lrc": f.suffix.lower() == ".lrc",
            })
    return {"files": files}


@app.get("/api/outputs/{path:path}")
async def download_output(path: str):
    full = OUTPUT_DIR / path
    if not full.exists() or not full.is_file():
        return JSONResponse({"error": "File not found"}, status_code=404)
    return FileResponse(full, filename=full.name)


# ─── Karaoke Pipeline ────────────────────────────────────────────────────────

@app.post("/api/karaoke/start")
async def start_karaoke(
    urls: str = Form(...),
    whisper_model: str = Form("base"),
    language: str = Form("en"),
    separator_model: str = Form("model_bs_roformer_ep_317_sdr_12.9755.ckpt"),
    resolution: str = Form("1920x1080"),
    font_name: str = Form("Arial"),
    font_color: str = Form("#FFFFFF"),
    highlight_color: str = Form("#FFD400"),
    bg_color: str = Form("#000000"),
    bitrate: str = Form("192"),
    edit_lyrics: bool = Form(True),
):
    job_id = str(uuid.uuid4())[:8]
    url_list = [u.strip() for u in urls.split("\n") if u.strip()]
    if not url_list:
        return JSONResponse({"error": "No URLs provided"}, status_code=400)

    job = Job(job_id, "karaoke")
    job._lyrics_event = asyncio.Event()
    if not edit_lyrics:
        job._lyrics_event.set()
    jobs[job_id] = job

    asyncio.create_task(_run_karaoke(
        job, url_list, whisper_model, language, separator_model,
        resolution, font_name, font_color, highlight_color, bg_color,
        bitrate, edit_lyrics,
    ))
    return {"job_id": job_id}


async def _run_karaoke(
    job: Job, urls: list[str], whisper_model: str, language: str,
    separator_model: str, resolution: str, font_name: str,
    font_color: str, highlight_color: str, bg_color: str,
    bitrate: str, edit_lyrics: bool,
):
    try:
        env = get_env()
        work_dir = WORK_DIR / f"karaoke_{job.id}"
        work_dir.mkdir(parents=True, exist_ok=True)
        dl_dir = work_dir / "download"

        cookies = get_cookies_path()

        # ── Phase 1: Download ──
        await job.log("═" * 60)
        await job.log(f"  Phase 1: Downloading {len(urls)} URL(s)")
        await job.log("═" * 60)
        await job.set_progress(1)

        for ui, url in enumerate(urls):
            if job.cancelled:
                await job.finish(False, "Cancelled.")
                return
            await job.log(f"\n  [{ui+1}/{len(urls)}] {url}")
            url_dl_dir = dl_dir / f"url_{ui}"

            base_cmd = ["gamdl"]
            if cookies:
                base_cmd.extend(["--cookies-path", cookies])
            base_cmd.extend(["--output-path", str(url_dl_dir)])
            base_cmd.extend(["--synced-lyrics-format", "lrc"])
            base_cmd.append("--overwrite")

            # Try AAC first, fall back to default
            cmd = base_cmd + ["--song-codec", "aac", url]
            if not await job.run_cmd(cmd, env=env):
                if job.cancelled:
                    await job.finish(False, "Cancelled.")
                    return
                await job.log("  AAC not available, retrying with default codec...")
                cmd = base_cmd + [url]
                if not await job.run_cmd(cmd, env=env):
                    if job.cancelled:
                        await job.finish(False, "Cancelled.")
                        return
                    await job.log(f"  WARNING: Download failed for URL {ui+1}")
                    continue

        await job.set_progress(10)

        # ── Find audio + LRC pairs ──
        songs = []
        audio_exts = {".m4a", ".mp3", ".flac", ".wav", ".ogg"}
        for audio_file in sorted(dl_dir.rglob("*")):
            if audio_file.suffix.lower() in audio_exts:
                lrc_file = audio_file.with_suffix(".lrc")
                if lrc_file.exists():
                    songs.append((audio_file, lrc_file))
                else:
                    lrc_files = list(audio_file.parent.glob("*.lrc"))
                    if lrc_files:
                        songs.append((audio_file, lrc_files[0]))
                    else:
                        await job.log(f"  ⚠ No LRC for: {audio_file.name}")

        if not songs:
            await job.finish(False, "No songs with synced lyrics found.")
            return

        await job.log(f"\n  Found {len(songs)} song(s) with lyrics.")

        # ── Pause for lyrics editing ──
        if edit_lyrics:
            await job.log("\n  ⏸ Pausing for lyrics review/editing...")
            song_data = []
            for audio_path, lrc_path in songs:
                song_data.append({
                    "audio": audio_path.stem,
                    "lrc_path": str(lrc_path),
                    "lyrics": lrc_path.read_text(encoding="utf-8"),
                })
            await job.send_lyrics_edit(song_data)
            # Wait for frontend to signal lyrics saved
            await job._lyrics_event.wait()
            if job.cancelled:
                await job.finish(False, "Cancelled.")
                return
            await job.log("  ▶ Resuming — lyrics accepted.")

        # ── Detect encoders ──
        try:
            enc_check = await asyncio.create_subprocess_exec(
                "ffmpeg", "-encoders",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await enc_check.communicate()
            enc_list = stdout.decode()
        except Exception:
            enc_list = ""

        if "libx264" in enc_list:
            v_codec = ["libx264", "-preset", "medium", "-crf", "23"]
        elif "libx265" in enc_list:
            v_codec = ["libx265", "-preset", "medium", "-crf", "28"]
        else:
            v_codec = ["mpeg4", "-q:v", "5"]

        if "aac" in enc_list:
            a_codec = ["aac", "-b:a", f"{bitrate}k"]
        elif "libmp3lame" in enc_list:
            a_codec = ["libmp3lame", "-b:a", f"{bitrate}k"]
        else:
            a_codec = ["copy"]

        res_parts = resolution.split("x")
        res_x, res_y = int(res_parts[0]), int(res_parts[1])
        font_size = max(36, int(60 * res_y / 1080))

        # ── Phase 2: Process each song ──
        total_songs = len(songs)
        completed = 0
        failed = 0

        for si, (audio_file, lrc_file) in enumerate(songs):
            if job.cancelled:
                await job.finish(False, f"Cancelled after {completed}/{total_songs}.")
                return

            song_name = audio_file.stem
            # Try metadata
            try:
                probe = await asyncio.create_subprocess_exec(
                    "ffprobe", "-v", "quiet", "-print_format", "json",
                    "-show_entries", "format_tags=artist,title",
                    str(audio_file),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, _ = await probe.communicate()
                if probe.returncode == 0:
                    meta = json.loads(stdout.decode())
                    tags = meta.get("format", {}).get("tags", {})
                    artist = tags.get("artist") or tags.get("ARTIST", "")
                    title = tags.get("title") or tags.get("TITLE", "")
                    if artist and title:
                        song_name = f"{artist} - {title}"
                    elif title:
                        song_name = title
            except Exception:
                pass
            song_name = re.sub(r'[<>:"/\\|?*]', '_', song_name).strip()

            song_base = 10 + (85 * si / total_songs)
            song_span = 85 / total_songs

            await job.log(f"\n{'━' * 60}")
            await job.log(f"  Song {si+1}/{total_songs}: {song_name}")
            await job.log(f"{'━' * 60}")

            try:
                # ── Step A: Separate ──
                await job.log("\n  [A] Separating vocals & instrumental...")
                sep_dir = work_dir / f"separated_{si}"
                sep_dir.mkdir(parents=True, exist_ok=True)

                sep_input = audio_file
                if audio_file.suffix.lower() in (".m4a", ".aac", ".mp3", ".ogg", ".opus"):
                    wav_path = work_dir / f"input_{si}.wav"
                    conv_cmd = [
                        "ffmpeg", "-y", "-i", str(audio_file),
                        "-acodec", "pcm_s16le", "-ar", "44100",
                        str(wav_path),
                    ]
                    await job.log(f"  Converting {audio_file.suffix} → WAV...")
                    if not await job.run_cmd(conv_cmd, env=env):
                        await job.log(f"  ✗ FFmpeg conversion failed, skipping.")
                        failed += 1
                        continue
                    sep_input = wav_path

                cmd = [
                    "audio-separator", str(sep_input),
                    "-m", separator_model,
                    "--output_dir", str(sep_dir),
                    "--output_format", "WAV",
                    "--normalization", "0.9",
                ]
                await job.set_progress(song_base + song_span * 0.05)
                if not await job.run_cmd(cmd, env=env):
                    await job.log(f"  ✗ Separation failed, skipping.")
                    failed += 1
                    continue
                await job.set_progress(song_base + song_span * 0.35)

                vocals_path = None
                no_vocals_path = None
                for f in sep_dir.iterdir():
                    fn = f.name.lower()
                    if "(vocals)" in fn and f.suffix.lower() == ".wav":
                        vocals_path = f
                    elif ("(instrumental)" in fn or "(no_vocals)" in fn
                          or "no_vocals" in fn) and f.suffix.lower() == ".wav":
                        no_vocals_path = f

                if not no_vocals_path:
                    for f in sep_dir.iterdir():
                        fn = f.name.lower()
                        if "(vocals)" not in fn and f.suffix.lower() == ".wav":
                            no_vocals_path = f

                if not vocals_path or not no_vocals_path:
                    await job.log("  ✗ Separated files not found, skipping.")
                    failed += 1
                    continue

                # ── Step B: Align ──
                await job.log("\n  [B] Aligning lyrics word-by-word...")
                lyrics_text = lrc_file.read_text(encoding="utf-8")
                lrc_lines = _parse_lrc(lyrics_text)
                if not lrc_lines:
                    await job.log("  ✗ No lyrics parsed, skipping.")
                    failed += 1
                    continue

                plain_text = "\n".join(
                    s["text"] for s in lrc_lines if s.get("text"))
                await job.log(f"  Parsed {len(lrc_lines)} lyric lines")

                # Run alignment in thread pool (CPU-bound)
                import stable_whisper
                await job.log(f"  Loading Whisper model '{whisper_model}'...")
                loop = asyncio.get_event_loop()
                model = await loop.run_in_executor(
                    None, stable_whisper.load_model, whisper_model)
                await job.log("  Aligning...")
                await job.set_progress(song_base + song_span * 0.45)
                result = await loop.run_in_executor(
                    None, lambda: model.align(
                        str(vocals_path), plain_text, language=language))
                await job.log("  Alignment complete!")

                del model
                import torch, gc
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                gc.collect()
                await job.set_progress(song_base + song_span * 0.60)

                # ── Remap words ──
                all_words = []
                for seg in result.segments:
                    if seg.words:
                        all_words.extend(seg.words)

                def _strip(s):
                    return re.sub(r'[^a-z0-9]', '', s.lower())

                karaoke_lines = []
                word_idx = 0
                for li, lrc_line in enumerate(lrc_lines):
                    orig_text = lrc_line["text"]
                    orig_words = orig_text.split()
                    n_orig = len(orig_words)
                    lrc_start = lrc_line["start"]
                    line_words = []

                    for _ in range(n_orig):
                        if word_idx < len(all_words):
                            line_words.append(all_words[word_idx])
                            word_idx += 1

                    orig_stripped = _strip(orig_text)
                    got_stripped = _strip(
                        " ".join(w.word for w in line_words))
                    extras = 0
                    while (len(got_stripped) < len(orig_stripped) - 2
                           and word_idx < len(all_words) and extras < 3):
                        line_words.append(all_words[word_idx])
                        got_stripped = _strip(
                            " ".join(w.word for w in line_words))
                        word_idx += 1
                        extras += 1

                    if line_words:
                        aligned_start = line_words[0].start
                        aligned_end = line_words[-1].end

                        drift = aligned_start - lrc_start
                        if abs(drift) > 2.0:
                            for w in line_words:
                                w.start -= drift
                                w.end -= drift
                            aligned_start = line_words[0].start
                            aligned_end = line_words[-1].end

                        # Sanitize word timestamps within line
                        next_lrc_ts = (lrc_lines[li + 1]["start"]
                                       if li + 1 < len(lrc_lines) else None)
                        line_deadline = (next_lrc_ts if next_lrc_ts
                                         else aligned_start + 10.0)

                        needs_fix = False
                        for wi, w in enumerate(line_words):
                            if (w.start < aligned_start - 0.5
                                    or w.start > line_deadline
                                    or w.end > line_deadline + 2.0):
                                needs_fix = True
                                break
                            if wi < len(line_words) - 1:
                                nw = line_words[wi + 1]
                                if nw.start - w.end > 5.0:
                                    needs_fix = True
                                    break
                        if len(line_words) > 2:
                            unique_starts = len(set(
                                round(w.start, 2) for w in line_words))
                            if unique_starts <= 2:
                                needs_fix = True

                        if needs_fix:
                            line_dur = line_deadline - aligned_start
                            word_dur = (line_dur * 0.8) / max(len(line_words), 1)
                            for wi, w in enumerate(line_words):
                                w.start = aligned_start + wi * word_dur
                                w.end = w.start + word_dur * 0.95
                            aligned_end = line_words[-1].end

                        if karaoke_lines:
                            prev_end = karaoke_lines[-1]["end"]
                            if aligned_start < prev_end:
                                shift = prev_end - aligned_start + 0.05
                                for w in line_words:
                                    w.start += shift
                                    w.end += shift
                                aligned_start = line_words[0].start
                                aligned_end = line_words[-1].end

                        if next_lrc_ts and aligned_end > next_lrc_ts:
                            aligned_end = next_lrc_ts - 0.05

                        karaoke_lines.append({
                            "text": orig_text,
                            "start": aligned_start,
                            "end": aligned_end,
                            "words": line_words,
                        })
                    else:
                        next_start = (lrc_lines[li + 1]["start"]
                                      if li + 1 < len(lrc_lines)
                                      else lrc_start + 3.0)
                        karaoke_lines.append({
                            "text": orig_text,
                            "start": lrc_start,
                            "end": next_start - 0.05,
                            "words": [],
                        })

                # ── Step C: Generate ASS + LRC ──
                await job.log(f"\n  [C] Generating subtitle files...")
                final_dir = OUTPUT_DIR / song_name
                final_dir.mkdir(parents=True, exist_ok=True)

                ass_path = work_dir / f"subtitle_{si}.ass"
                _generate_ass(
                    karaoke_lines, ass_path, res_x, res_y,
                    font_name, font_size, font_color, highlight_color,
                )

                # Enhanced LRC
                lrc_out = final_dir / f"{song_name}.lrc"
                _generate_enhanced_lrc(karaoke_lines, lrc_out)

                # Original LRC copy
                shutil.copy2(lrc_file,
                             final_dir / f"{song_name}_original.lrc")

                await job.set_progress(song_base + song_span * 0.70)

                # ── Step D: Render video ──
                await job.log(f"\n  [D] Rendering karaoke video...")
                output_mp4 = final_dir / f"{song_name}.mp4"

                ass_escaped = str(ass_path).replace("'", "'\\''").replace(":", "\\:")
                vf = (f"color=c={bg_color}:s={res_x}x{res_y}:r=30,"
                      f"ass='{ass_escaped}'")

                ffmpeg_cmd = [
                    "ffmpeg", "-y",
                    "-i", str(no_vocals_path),
                    "-f", "lavfi", "-i",
                    f"color=c={bg_color}:s={res_x}x{res_y}:r=30",
                    "-filter_complex",
                    f"[1:v]ass='{ass_escaped}'[v]",
                    "-map", "[v]", "-map", "0:a",
                    "-c:v", *v_codec,
                    "-c:a", *a_codec,
                    "-shortest",
                    str(output_mp4),
                ]
                await job.set_progress(song_base + song_span * 0.75)
                if not await job.run_cmd(ffmpeg_cmd, env=env):
                    await job.log("  ✗ FFmpeg render failed, skipping.")
                    failed += 1
                    continue

                await job.set_progress(song_base + song_span * 0.95)
                completed += 1
                await job.log(f"  ✓ Done: {output_mp4.name}")

            except Exception as e:
                await job.log(f"  ✗ Error: {e}")
                failed += 1
                continue

        # Cleanup
        try:
            shutil.rmtree(work_dir)
        except Exception:
            pass

        msg = f"Completed {completed}/{total_songs} songs"
        if failed:
            msg += f" ({failed} failed)"
        await job.set_progress(100)
        await job.finish(completed > 0, msg, {
            "completed": completed, "failed": failed,
        })

    except Exception as e:
        await job.finish(False, f"Pipeline error: {e}")


# ─── Stem Separation ─────────────────────────────────────────────────────────

@app.post("/api/separate/start")
async def start_separation(
    file: UploadFile = File(...),
    model: str = Form("model_bs_roformer_ep_317_sdr_12.9755.ckpt"),
):
    job_id = str(uuid.uuid4())[:8]
    job = Job(job_id, "separate")
    jobs[job_id] = job

    # Save uploaded file
    upload_dir = WORK_DIR / f"sep_{job_id}"
    upload_dir.mkdir(parents=True, exist_ok=True)
    input_path = upload_dir / file.filename
    content = await file.read()
    input_path.write_bytes(content)

    asyncio.create_task(_run_separation(job, input_path, model, upload_dir))
    return {"job_id": job_id}


async def _run_separation(job: Job, input_path: Path, model: str, work_dir: Path):
    try:
        env = get_env()
        sep_dir = work_dir / "output"
        sep_dir.mkdir(exist_ok=True)

        # Convert if needed
        sep_input = input_path
        if input_path.suffix.lower() in (".m4a", ".aac", ".mp3", ".ogg", ".opus"):
            wav_path = work_dir / "input.wav"
            if not await job.run_cmd([
                "ffmpeg", "-y", "-i", str(input_path),
                "-acodec", "pcm_s16le", "-ar", "44100", str(wav_path),
            ], env=env):
                await job.finish(False, "FFmpeg conversion failed.")
                return
            sep_input = wav_path

        cmd = [
            "audio-separator", str(sep_input),
            "-m", model,
            "--output_dir", str(sep_dir),
            "--output_format", "WAV",
            "--normalization", "0.9",
        ]

        if not await job.run_cmd(cmd, env=env):
            await job.finish(False, "Separation failed.")
            return

        # Copy outputs to final location
        out_dir = OUTPUT_DIR / f"separated_{input_path.stem}"
        out_dir.mkdir(parents=True, exist_ok=True)
        output_files = []
        for f in sep_dir.iterdir():
            if f.is_file() and f.suffix.lower() == ".wav":
                dest = out_dir / f.name
                shutil.copy2(f, dest)
                output_files.append(str(dest.relative_to(OUTPUT_DIR)))

        shutil.rmtree(work_dir, ignore_errors=True)
        await job.set_progress(100)
        await job.finish(True, "Separation complete.", {"files": output_files})

    except Exception as e:
        await job.finish(False, f"Error: {e}")


# ─── Apple Music Download ────────────────────────────────────────────────────

@app.post("/api/download/start")
async def start_download(
    urls: str = Form(...),
    song_codec: str = Form("aac"),
    save_lyrics: bool = Form(True),
    lyrics_format: str = Form("lrc"),
    save_cover: bool = Form(False),
    overwrite: bool = Form(True),
):
    job_id = str(uuid.uuid4())[:8]
    url_list = [u.strip() for u in urls.split("\n") if u.strip()]
    if not url_list:
        return JSONResponse({"error": "No URLs"}, status_code=400)

    job = Job(job_id, "download")
    jobs[job_id] = job

    asyncio.create_task(_run_download(
        job, url_list, song_codec, save_lyrics,
        lyrics_format, save_cover, overwrite,
    ))
    return {"job_id": job_id}


async def _run_download(
    job: Job, urls: list[str], song_codec: str,
    save_lyrics: bool, lyrics_format: str,
    save_cover: bool, overwrite: bool,
):
    try:
        env = get_env()
        cookies = get_cookies_path()
        dl_dir = OUTPUT_DIR / "downloads"
        dl_dir.mkdir(exist_ok=True)

        total = len(urls)
        for ui, url in enumerate(urls):
            if job.cancelled:
                await job.finish(False, "Cancelled.")
                return
            await job.log(f"\n[{ui+1}/{total}] {url}")

            cmd = ["gamdl"]
            if cookies:
                cmd.extend(["--cookies-path", cookies])
            cmd.extend(["--output-path", str(dl_dir)])
            if song_codec:
                cmd.extend(["--song-codec", song_codec])
            if not save_lyrics:
                cmd.append("--no-synced-lyrics")
            else:
                cmd.extend(["--synced-lyrics-format", lyrics_format])
            if save_cover:
                cmd.append("--save-cover")
            if overwrite:
                cmd.append("--overwrite")
            cmd.append(url)

            if not await job.run_cmd(cmd, env=env):
                if job.cancelled:
                    await job.finish(False, "Cancelled.")
                    return
                # Try without explicit codec
                if song_codec and song_codec != "aac-he":
                    await job.log("  Retrying without explicit codec...")
                    cmd2 = ["gamdl"]
                    if cookies:
                        cmd2.extend(["--cookies-path", cookies])
                    cmd2.extend(["--output-path", str(dl_dir)])
                    if not save_lyrics:
                        cmd2.append("--no-synced-lyrics")
                    else:
                        cmd2.extend(["--synced-lyrics-format", lyrics_format])
                    if save_cover:
                        cmd2.append("--save-cover")
                    if overwrite:
                        cmd2.append("--overwrite")
                    cmd2.append(url)
                    await job.run_cmd(cmd2, env=env)

            await job.set_progress((ui + 1) / total * 100)

        await job.finish(True, f"Downloaded {total} URL(s).")
    except Exception as e:
        await job.finish(False, f"Error: {e}")


# ─── Lyrics editing endpoint ─────────────────────────────────────────────────

@app.post("/api/lyrics/save")
async def save_lyrics(data: dict):
    """Save edited lyrics back to LRC files."""
    for item in data.get("songs", []):
        path = Path(item["lrc_path"])
        if path.exists():
            path.write_text(item["lyrics"], encoding="utf-8")
    return {"ok": True}


# ─── LRC Helpers ──────────────────────────────────────────────────────────────

def _parse_lrc(text: str) -> list[dict]:
    segments = []
    for line in text.splitlines():
        match = re.match(r'\[(\d+):(\d+\.\d+)\]\s*(.*)', line)
        if match and match.group(3).strip():
            mins, secs = float(match.group(1)), float(match.group(2))
            segments.append({
                "start": mins * 60 + secs,
                "text": match.group(3).strip(),
            })
    return segments


def _fmt_lrc_ts(seconds: float) -> str:
    m = int(seconds // 60)
    s = seconds % 60
    return f"[{m:02d}:{s:05.2f}]"


def _fmt_word_ts(seconds: float) -> str:
    m = int(seconds // 60)
    s = seconds % 60
    return f"<{m:02d}:{s:05.2f}>"


def _generate_enhanced_lrc(karaoke_lines: list[dict], output_path: Path):
    with open(output_path, "w", encoding="utf-8") as f:
        for kl in karaoke_lines:
            ts = _fmt_lrc_ts(kl["start"])
            if kl["words"]:
                parts = []
                for w in kl["words"]:
                    parts.append(f"{_fmt_word_ts(w.start)} {w.word.strip()}")
                f.write(f"{ts} {''.join(parts)}\n")
            else:
                f.write(f"{ts} {kl['text']}\n")


def _hex_to_ass(hex_color: str) -> str:
    """Convert #RRGGBB to ASS &H00BBGGRR format."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"&H00{b:02X}{g:02X}{r:02X}"


def _is_backing_vocal(text: str) -> bool:
    return bool(re.match(r'^\s*[\(\[\{].*[\)\]\}]\s*$', text))


def _generate_ass(
    karaoke_lines: list[dict], output_path: Path,
    res_x: int, res_y: int, font_name: str, font_size: int,
    font_color: str, highlight_color: str,
):
    primary_ass = _hex_to_ass(highlight_color)
    secondary_ass = _hex_to_ass(font_color)
    outline_ass = "&H00000000"
    back_ass = "&H80000000"

    active_y = int(res_y * 0.40)
    upcoming_y = int(res_y * 0.56)
    backing_y = int(res_y * 0.48)
    backing_fs = int(font_size * 0.65)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("[Script Info]\n")
        f.write(f"PlayResX: {res_x}\n")
        f.write(f"PlayResY: {res_y}\n")
        f.write("ScaledBorderAndShadow: yes\n\n")

        f.write("[V4+ Styles]\n")
        f.write("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour,"
                " OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut,"
                " ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow,"
                " Alignment, MarginL, MarginR, MarginV, Encoding\n")

        f.write(f"Style: Active,{font_name},{font_size},{primary_ass},"
                f"{secondary_ass},{outline_ass},{back_ass},"
                f"-1,0,0,0,100,100,0,0,1,3,1,5,10,10,{active_y},1\n")
        f.write(f"Style: Upcoming,{font_name},{font_size},{secondary_ass},"
                f"{secondary_ass},{outline_ass},{back_ass},"
                f"0,0,0,0,100,100,0,0,1,2,0,5,10,10,{upcoming_y},1\n")
        f.write(f"Style: Backing,{font_name},{backing_fs},{primary_ass},"
                f"{secondary_ass},{outline_ass},{back_ass},"
                f"0,-1,0,0,100,100,0,0,1,2,0,5,10,10,{backing_y},1\n\n")

        f.write("[Events]\n")
        f.write("Format: Layer, Start, End, Style, Name, "
                "MarginL, MarginR, MarginV, Effect, Text\n")

        main_lines = [(i, kl) for i, kl in enumerate(karaoke_lines)
                      if not _is_backing_vocal(kl["text"])]
        backing_lines = [(i, kl) for i, kl in enumerate(karaoke_lines)
                         if _is_backing_vocal(kl["text"])]

        def _ts(s):
            h = int(s // 3600)
            m = int((s % 3600) // 60)
            sec = s % 60
            return f"{h}:{m:02d}:{sec:05.2f}"

        for mi, (idx, kl) in enumerate(main_lines):
            start = kl["start"]
            end = kl["end"]

            # Active line with karaoke
            if kl["words"]:
                kf_parts = []
                cursor = start
                for w in kl["words"]:
                    dur = w.end - cursor
                    dur_cs = max(1, int(dur * 100))
                    kf_parts.append(f"{{\\kf{dur_cs}}}{w.word.strip()}")
                    cursor = w.end
                text = " ".join(kf_parts)
            else:
                dur_cs = max(1, int((end - start) * 100))
                text = f"{{\\kf{dur_cs}}}{kl['text']}"

            f.write(f"Dialogue: 1,{_ts(start)},{_ts(end)},Active,,0,0,0,,{text}\n")

            # Upcoming preview
            if mi + 1 < len(main_lines):
                next_kl = main_lines[mi + 1][1]
                preview_start = start
                preview_end = next_kl["start"]
                if preview_end > preview_start:
                    f.write(f"Dialogue: 0,{_ts(preview_start)},{_ts(preview_end)},"
                            f"Upcoming,,0,0,0,,{next_kl['text']}\n")

        # Backing vocals
        for idx, kl in backing_lines:
            parent = None
            for mi, (midx, mkl) in enumerate(main_lines):
                if mkl["start"] <= kl["start"] <= mkl["end"]:
                    parent = mkl
                    break
            if parent:
                if kl["words"]:
                    kf_parts = []
                    cursor = kl["start"]
                    for w in kl["words"]:
                        dur = w.end - cursor
                        dur_cs = max(1, int(dur * 100))
                        kf_parts.append(f"{{\\kf{dur_cs}}}{w.word.strip()}")
                        cursor = w.end
                    text = " ".join(kf_parts)
                else:
                    dur_cs = max(1, int((kl["end"] - kl["start"]) * 100))
                    text = f"{{\\kf{dur_cs}}}{kl['text']}"
                f.write(f"Dialogue: 0,{_ts(kl['start'])},{_ts(kl['end'])},"
                        f"Backing,,0,0,0,,{text}\n")


# ─── Serve frontend ──────────────────────────────────────────────────────────

FRONTEND_DIR = Path(__file__).parent.parent / "frontend" / "build"
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
