---
title: ITMC Auto Watermark
emoji: 💧
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 8501
pinned: false
short_description: Batch watermark images and videos with one or more logos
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

## Deployment (Hugging Face Space)

The app runs as a Docker Space. `README.md`'s header holds the Space settings (`sdk: docker`, `app_port: 8501`).

- **Automatic**: after CI passes on `main`, the `Deploy to Hugging Face Space` workflow uploads the app files to the Space, which then rebuilds.
  It needs a repository secret `HF_TOKEN` (Hugging Face token with write access) and a repository variable `HF_SPACE` (e.g. `kirizakuga/itmc-auto-watermark`).
- **Manual**:

```bash
pip install huggingface_hub==1.33.0
HF_TOKEN=... python scripts/deploy_hf_space.py <owner>/<space-name>
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```

## Layout

| File | Purpose |
|---|---|
| `test.py` | Streamlit interface (app entry point) |
| `watermark.py` | FFmpeg processing core, no Streamlit dependency |
| `tests/` | Pytest suite, runs real FFmpeg on generated media |
| `.streamlit/config.toml` | Upload limit and server settings |
| `scripts/deploy_hf_space.py` | Uploads the app to the Hugging Face Space |
| `docs/` | PRD, architecture, technical spec, changelog |
