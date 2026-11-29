---
title: ITMC Auto Watermark
emoji: 💧
colorFrom: blue
colorTo: indigo
sdk: streamlit
app_file: test.py
pinned: false
---

# ITMC Auto Watermark

Streamlit web tool that stamps one or more PNG logos (the default logo, your own, or both) onto batches of images and videos using FFmpeg,
then returns everything as one ZIP file. Uploads up to 1.5 GB per file.

## Run locally

Requires Python 3.11 and FFmpeg (with `ffprobe`) on the PATH.

```bash
pip install -r requirements.txt
streamlit run test.py
```

## Run with Docker

```bash
docker build -t itmc-watermark .
docker run -p 8501:8501 itmc-watermark
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```

## Layout

| File | Purpose |
|---|---|
| `test.py` | Streamlit interface (entry point used by Streamlit Cloud / Hugging Face) |
| `watermark.py` | FFmpeg processing core, no Streamlit dependency |
| `tests/` | Pytest suite, runs real FFmpeg on generated media |
| `.streamlit/config.toml` | Upload limit and server settings |
| `docs/` | PRD, architecture, technical spec, changelog |
