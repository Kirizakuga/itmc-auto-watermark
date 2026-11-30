# Technical Specifications

## Environment
- **Runtime**: Python 3.11
- **Base Image**: `python:3.11-slim`
- **System Binaries**: `ffmpeg` and `ffprobe` (apt package `ffmpeg`). Tested with FFmpeg 5.1, 6.1 and 7.1.

## Dependencies
- `streamlit==1.67.0`: web framework (pinned; the app uses `st.html(unsafe_allow_javascript=...)`, `st.image(alt=...)` and `st.download_button(on_click="ignore")` with deferred data).
- Development only (`requirements-dev.txt`): `pytest`, `pillow` (used to build an EXIF test image).

## Processing Logic
- **Logo layout (drag-and-drop)**: the user places logos on the first uploaded file in `logo_editor.py` (a `st.components.v2` component: mouse/touch drag to move, corner handle to resize; keyboard: Tab to select, arrow keys to move, Shift for big steps, `+`/`-` to resize).
  - Snapping like Canva: while dragging, a logo's left / centre / right (and top / middle / bottom) snap to the photo's edges and centre lines and to other logos' edges and centres within about 8 screen pixels, with pink guide lines; the resize handle snaps the right edge the same way. Hold Alt to turn snapping off. Hold Shift while dragging to move in a straight line (horizontal or vertical, whichever you start with).
  - Toolbar: **Căn giữa** centres the whole block of logos horizontally (gaps kept); **Thẳng hàng** puts every logo's centre on one horizontal line (the selected logo's, or the leftmost); **Cách đều** spaces 3+ logos evenly between the leftmost and rightmost.
  - The layout is stored per logo as `box = {x, y, w}`: top-left corner and width as fractions of the first file (`x`, `w` of its width, `y` of its height). Height follows the logo's own aspect ratio.
  - Transparent borders around a PNG logo are trimmed first (`alphaextract,bbox`), in the editor and in the output alike, so what you see is what you get.
  - New logos start in different corners, at a size of 30% of the shorter side by visual area (`logo_editor.default_box`). Logos never move each other; later logos are drawn on top.
  - The editor keeps its own state across Streamlit reruns and only takes positions from Python for logos it hasn't seen, because the data Python sends back lags one interaction behind.
  - **Every other file**: the whole block of logos from the first file is stamped on, scaled by `min(W / W_ref, H / H_ref)` and kept against the same edge (top / bottom, left / centre / right) (`fit_layout_to`).
- **Filter Graph**: `[i:v]crop=...,scale=W:H[logoN];[prev][logoN]overlay=X:Y[next]` per logo, chained; input `0` is the media, the last output is `[out]`.
- **Logo list**: processing functions take `logos`, a list of dicts with `path` and `box`, plus `reference_size` (the first file's frame size).
- **Images**: output keeps the input format. JPEG `-q:v 2`, WebP `libwebp -quality 95`, PNG lossless. EXIF orientation is applied by FFmpeg.
- **Videos**: MP4, `libx264`, `crf=20`, `preset=fast`, `yuv420p`, `+faststart`. Audio is copied; if the codec cannot be stored in MP4 (e.g. WMA, MS ADPCM), it is re-encoded to AAC 192 kb/s.
- **Previews**: single PNG frame via `image2pipe`; empty output is reported as an error.
- **ZIP names**: `watermarked_<name>`, path components and Windows-invalid characters removed, duplicates numbered, videos renamed to `.mp4`.

## Limits
- Upload limit: 1500 MB per file (`.streamlit/config.toml`).

## Supported Formats
- **Images**: `png`, `jpg`, `jpeg`, `webp`.
- **Videos**: `mp4`, `mov`, `avi`.
