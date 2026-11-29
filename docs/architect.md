# Architecture Decisions

## Core Framework
- **FFmpeg / ffprobe**: the engine for all media processing (images and videos) and for reading video duration.
- **Streamlit**: interactive web interface.

## Application Structure
- `watermark.py` holds all FFmpeg logic (filter graph, image/video processing, previews, ZIP naming). It has no Streamlit import, so it is unit-tested directly.
- `test.py` is only the interface: widgets, session state, progress and download.
- **Multiple logos**: the interface builds an ordered logo list (default logo if ticked, then uploaded logos). Each logo's settings live in `st.session_state` under keys prefixed with a stable id (`logo_default`, or `logo_<file_id>` for uploads), so settings survive reruns and adding or removing other logos. FFmpeg applies them in one pass with a chained overlay graph.

## Processing Model
- **Disk-based processing**: each uploaded file is written to a temporary file, processed by FFmpeg into another temporary file, added to the ZIP, and both temporary files are deleted immediately. Only one input/output pair is on disk at a time besides the ZIP.
- **Memory**: Streamlit itself keeps uploaded files in RAM, and the ZIP is read into memory once when the user clicks download. The app does not hold decoded media in RAM.
- **Sequential batch**: files are processed one at a time; FFmpeg uses multiple threads per file.
- **Result persistence**: the ZIP lives in a per-session temporary directory referenced from `st.session_state`, so it survives reruns (the download button uses `on_click="ignore"` and deferred data). It is discarded when the files, logo or settings change, or when all files are removed.
- **Preview source cache**: the first uploaded file is copied to disk once per session and reused for previews and the duration probe.
- **Timeouts**: every FFmpeg call has a time limit (images 120 s, previews 60 s, videos 2 h) so one bad file cannot hang the session.

## Deployment
- **Primary: Hugging Face Docker Space.** Chosen over Streamlit Community Cloud because the app holds uploads of up to 1.5 GB in memory and encodes video on the CPU; the free Space tier offers far more RAM and CPU. The Space builds the repo's `Dockerfile`.
- **Docker image**: `python:3.11-slim` with Debian FFmpeg, runs as uid 1000 (required by Spaces), includes `.streamlit/config.toml`.
- **Pipeline**: CI (`.github/workflows/ci.yml`) runs the tests; on success on `main`, `.github/workflows/deploy-hf-space.yml` runs `scripts/deploy_hf_space.py`, which uploads only the files the image needs.
- **XSRF protection stays off** in `config.toml`: the Space shows the app in an iframe on huggingface.co, where Streamlit's XSRF cookie is blocked and uploads would fail.
- **Streamlit Community Cloud** still works from the same repo (`requirements.txt`, `packages.txt`, `.python-version`) as a fallback.

## Fast Seeking
- Video previews put `-ss` before `-i` to jump directly to the nearest keyframe. The timestamp slider is limited to the video duration read with ffprobe.
