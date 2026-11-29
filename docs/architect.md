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
- **Production: Streamlit Community Cloud**, deployed from `main` and redeployed automatically on every merge. Uses `requirements.txt` (pinned Streamlit), `packages.txt` (FFmpeg) and `.python-version`.
- **Docker image** (for local runs or a future VPS): `python:3.11-slim` with Debian FFmpeg, runs as a non-root user (uid 1000), includes `.streamlit/config.toml`.
- **CI** (`.github/workflows/ci.yml`) runs the tests on every push and pull request.
- **Hugging Face Spaces was evaluated and dropped (2026-11-29)**: Docker Spaces on the free CPU tier now require a paid PRO subscription.
- **Known limit**: Streamlit Cloud gives limited RAM and CPU. If large uploads or long videos start failing, move the Docker image to a small VPS.

## Fast Seeking
- Video previews put `-ss` before `-i` to jump directly to the nearest keyframe. The timestamp slider is limited to the video duration read with ffprobe.
