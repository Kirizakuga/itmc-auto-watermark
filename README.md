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

## Deployment

Production runs on **Streamlit Community Cloud**, deployed from the `main` branch.
It redeploys automatically after every merge. Streamlit Cloud reads `requirements.txt`
(pinned Streamlit), `packages.txt` (FFmpeg) and `.python-version`.

The `Dockerfile` is kept for running the app anywhere else (local, a VPS).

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
| `logo_editor.py` | Drag-and-drop logo editor (Streamlit custom component) |
| `tests/` | Pytest suite, runs real FFmpeg on generated media |
| `.streamlit/config.toml` | Upload limit and server settings |
| `docs/` | PRD, architecture, technical spec, changelog |
