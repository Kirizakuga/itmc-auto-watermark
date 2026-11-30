# Technical Specifications

## Environment
- **Runtime**: Python 3.11
- **Base Image**: `python:3.11-slim`
- **System Binaries**: `ffmpeg` and `ffprobe` (apt package `ffmpeg`). Tested with FFmpeg 5.1, 6.1 and 7.1.

## Dependencies
- `streamlit==1.67.0`: web framework (pinned; the app uses `st.html(unsafe_allow_javascript=...)`, `st.image(alt=...)` and `st.download_button(on_click="ignore")` with deferred data).
- Development only (`requirements-dev.txt`): `pytest`, `pillow` (used to build an EXIF test image).

## Processing Logic
- **Logo layout** (`compute_layout`, all in pixels, computed per file from its real frame size after rotation):
  - Size: `sqrt(logo_w * logo_h) = logo_scale_ratio * min(W, H)`, so every logo has the same visual weight on any photo size or orientation; capped to the area inside the margins.
  - Transparent borders around a PNG logo are trimmed first (`alphaextract,bbox`), so padding doesn't shrink or shift a logo.
  - Margin from every edge: `3%` of the shorter side.
  - `x_ratio` / `y_ratio` place a logo inside the margins: 0 = touching the left/top margin, 1 = the right/bottom margin.
  - Each logo is placed independently from its own settings; adding, removing or changing one logo never moves another. Later logos are drawn on top.
  - **The first file is the reference.** Logos are laid out once on the first uploaded file (what the preview shows). That whole block (sizes, gaps, nudges) is then stamped on every file in the batch, scaled by `min(W / W_ref, H / H_ref)` and kept against the same edge (top / bottom, and left / centre / right) as on the first file (`fit_layout_to`).
  - `x_offset_px` / `y_offset_px` are added last.
- **Filter Graph**: `[i:v]crop=...,scale=W:H[logoN];[prev][logoN]overlay=X:Y[next]` per logo, chained; input `0` is the media, the last output is `[out]`.
- **Logo list**: processing functions take `logos`, a list of dicts with `path`, `logo_scale_ratio`, `x_ratio`, `y_ratio`, `x_offset_px`, `y_offset_px`.
- **Images**: output keeps the input format. JPEG `-q:v 2`, WebP `libwebp -quality 95`, PNG lossless. EXIF orientation is applied by FFmpeg.
- **Videos**: MP4, `libx264`, `crf=20`, `preset=fast`, `yuv420p`, `+faststart`. Audio is copied; if the codec cannot be stored in MP4 (e.g. WMA, MS ADPCM), it is re-encoded to AAC 192 kb/s.
- **Previews**: single PNG frame via `image2pipe`; empty output is reported as an error.
- **ZIP names**: `watermarked_<name>`, path components and Windows-invalid characters removed, duplicates numbered, videos renamed to `.mp4`.

## Limits
- Upload limit: 1500 MB per file (`.streamlit/config.toml`).

## Supported Formats
- **Images**: `png`, `jpg`, `jpeg`, `webp`.
- **Videos**: `mp4`, `mov`, `avi`.
