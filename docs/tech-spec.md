# Technical Specifications

## Environment
- **Runtime**: Python 3.11
- **Base Image**: `python:3.11-slim`
- **System Binaries**: `ffmpeg` and `ffprobe` (apt package `ffmpeg`). Tested with FFmpeg 5.1, 6.1 and 7.1.

## Dependencies
- `streamlit==1.67.0`: web framework (pinned; the app uses `st.html(unsafe_allow_javascript=...)`, `st.image(alt=...)` and `st.download_button(on_click="ignore")` with deferred data).
- Development only (`requirements-dev.txt`): `pytest`, `pillow` (used to build an EXIF test image).

## Processing Logic
- **Filter Graph** (one scale + overlay pair per logo, chained; input `0` is the media, inputs `1..N` are the logos):
  `[1:v]scale=trunc(iw*{scale}/2)*2:-2[logo0];[0:v][logo0]overlay=(W-w)*{x}{+x_off}:(H-h)*{y}{+y_off}[v0];[2:v]scale=...[logo1];[v0][logo1]overlay=...[out]`
- **Logo list**: processing functions take `logos`, a list of dicts with `path`, `logo_scale_ratio`, `x_ratio`, `x_offset_px`, `y_ratio`, `y_offset_px`.
- **Images**: output keeps the input format. JPEG `-q:v 2`, WebP `libwebp -quality 95`, PNG lossless. EXIF orientation is applied by FFmpeg.
- **Videos**: MP4, `libx264`, `crf=20`, `preset=fast`, `yuv420p`, `+faststart`. Audio is copied; if the codec cannot be stored in MP4 (e.g. WMA, MS ADPCM), it is re-encoded to AAC 192 kb/s.
- **Previews**: single PNG frame via `image2pipe`; empty output is reported as an error.
- **ZIP names**: `watermarked_<name>`, path components and Windows-invalid characters removed, duplicates numbered, videos renamed to `.mp4`.

## Limits
- Upload limit: 1500 MB per file (`.streamlit/config.toml`).

## Supported Formats
- **Images**: `png`, `jpg`, `jpeg`, `webp`.
- **Videos**: `mp4`, `mov`, `avi`.
