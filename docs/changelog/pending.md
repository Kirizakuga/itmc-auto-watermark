# Pending Changes

[2026-05-11 20:45] - Entire Project - Complete migration from Pillow to FFmpeg.
- Added support for video watermarking (MP4, MOV, AVI).
- Implemented RAM-pipe processing for images to maintain zero-latency previews.
- Implemented Fast-Seek frame extraction for video previews.
- Switched base image to `python:3.11-slim` for stable FFmpeg support.
- Added `ThreadPoolExecutor` for parallel batch processing.

[17:15] - packages.txt - Create file - Added FFmpeg to fix FileNotFoundError in Streamlit Community Cloud.
[17:15] - test.py - Update UI - Injected Taste Skill CSS (Inter font, minimal UI, brutalist buttons) based on taste-skill conventions.
[2026-09-28] - test.py, docs - Feature: Free Logo Placement - Added 2D positioning presets and free X/Y movement sliders with top-center default.
[2026-09-28] - Deployment & Runtime Fixes:
- Added `.python-version` pinned to `3.11` to prevent Streamlit Cloud from defaulting to Python 3.14 (causing pyarrow segfault and ASGI issues).
- Kept `streamlit` aligned with Streamlit Cloud native environment to avoid 404 upload route mismatches.
- Added `.streamlit/config.toml` (maxUploadSize=200MB, CORS/XSRF disabled) aligned with Cloudflare Community Cloud proxy limits.
- Hardened `test.py` logo path resolution, safe video MIME detection, even-dimension logo scaling, and decode error handling.

[2026-11-29] - test.py - Accessibility (WCAG 2.2 AA) fixes:
- Page language set to Vietnamese (lang="vi"); English subtitle marked lang="en".
- Preview images now have alt text.
- Visible keyboard focus ring on the custom-styled buttons (Streamlit's default ring was being overridden).
- Contrast fixes: subtitle (#666 failed in dark theme), image caption (opacity 0.6 -> 0.85), slider values in dark theme.
- Removed decorative emoji from labels and headings; clearer slider labels (0 = left/top, 1 = right/bottom).
- Position preset switches to "Tùy chỉnh" when sliders are moved by hand.
- Progress text now lives inside the progress bar; clearer completion message.
- Video preview: timestamp slider limited to the real video length (ffprobe); empty-frame/FFmpeg errors shown as text instead of crashing.
[2026-11-29] - requirements.txt - Pinned streamlit==1.67.0 (tested version; needed for st.html(unsafe_allow_javascript) and st.image(alt)).
[2026-11-29] - Tech debt and bug fixes:
- Split FFmpeg logic into `watermark.py`; `test.py` is now only the interface. Removed unused legacy filter branch and per-file `gc.collect()`.
- Bug: the ZIP was lost when the download button was clicked (page rerun). The result now persists in the session and can be downloaded repeatedly; it is cleared when files or settings change.
- Bug: the whole ZIP was read into RAM on every rerun. It is now read only when the user clicks download.
- Bug: AVI/MOV files with audio that MP4 cannot hold (WMA, MS ADPCM) failed outright. Audio now falls back to AAC.
- Bug: WebP output used FFmpeg's default lossy quality (75). Now quality 95.
- Bug: file names inside the ZIP were not sanitized (path components, Windows-invalid characters).
- FFmpeg calls now have timeouts; per-file errors are listed with a short reason and full details in an expander.
- Video preview reuses one on-disk copy of the file instead of copying it on every click.
- Docker: `.dockerfileignore` renamed to `.dockerignore` (it was ignored before); the image now includes `.streamlit/config.toml`, so the 1.5 GB upload limit applies in Docker too.
- Added pytest suite (`tests/`), `requirements-dev.txt` and GitHub Actions CI running in `python:3.11-slim`.
- Untracked `.idea/` and added it to `.gitignore`.
- Docs rewritten to match the code (CRF, preset, upload limit, processing model, supported formats; HEIC was never supported).
[2026-11-29] - test.py, watermark.py - Feature: multiple logos.
- Users can keep the default logo and add one or more of their own (or turn the default off).
- Each logo has its own card with a thumbnail, position preset (Vietnamese names), size and fine-tune sliders.
- New logos start in different corners so they don't overlap; later logos are drawn on top.
- All logos are applied in a single FFmpeg pass (chained overlay filter).
[2026-11-29] - Deployment: Hugging Face Docker Space.
- README header switched to `sdk: docker` / `app_port: 8501`.
- Dockerfile runs as uid 1000 with a writable HOME, as Spaces require.
- Added `scripts/deploy_hf_space.py` and the `Deploy to Hugging Face Space` workflow (runs after CI passes on main; needs `HF_TOKEN` secret and `HF_SPACE` variable).
[2026-11-29] - Deployment: stay on Streamlit Community Cloud.
- Removed the Hugging Face deploy workflow and script: Docker Spaces on the free CPU tier now require a paid PRO subscription (first deploy failed with 402).
- Removed the Hugging Face header from README. The Dockerfile keeps the non-root user.
[2026-11-30] - test.py - Fix: TypeError on Streamlit Cloud after deploy (preview_image_pipe() missing 'config').
- Streamlit Cloud re-ran the new test.py but kept the old watermark module in memory. test.py now reloads watermark on every run, so deploys take effect without a manual reboot.
[2026-11-30] - watermark.py, test.py - Fix: misplaced logos when several are attached.
- Logo size was a fraction of the logo file's own pixels, so the same setting gave huge logos on small photos and tiny ones on large photos; it is now relative to each photo's shorter side (by visual area, so wide and square logos match).
- Margins were a fraction of the leftover space, so logos of different shapes sat at different distances from the edge; there is now one fixed margin.
- Logos with the same position now line up in a row instead of stacking; left / centre / right groups on the same edge no longer overlap, and shrink together if needed.
- Transparent padding around PNG logos is trimmed before sizing and placing.
[2026-11-30] - watermark.py, test.py - Simplified logo placement.
- Removed the automatic rows / push-aside layout: it could move an existing (nudged) logo when a new one was added.
- Each logo now sits exactly where its own settings put it; adding a logo never moves the others, and newer logos are drawn on top.
- The pixel "Nhích" sliders keep the chosen position name instead of switching it to "Tùy chỉnh".
[2026-11-30] - watermark.py, test.py - Feature: the first photo's logo layout is stamped on every photo.
- Logos are arranged once on the first uploaded file (the preview); that exact block of logos, with the same sizes and gaps, is scaled and placed against the same edge on every other photo or video in the batch.
- Before, each photo was laid out on its own, so on photos of a different shape the spacing between logos changed and logos could overlap.
[2026-11-30] - logo_editor.py, test.py, watermark.py - Feature: drag-and-drop logo editor.
- Replaces the position menus and sliders: logos are dragged and resized directly on the first photo (or a chosen video frame); keyboard alternative with arrow keys and + / -.
- The arrangement is applied identically, scaled, to every file in the batch. The processed output matches the editor to within 0.1%.
- Removed the automatic layout code (compute_layout) that caused the placement bugs.
[2026-11-30] - logo_editor.py - Editor: snapping, straight-line drag, align buttons.
- Canva-style magnetic snapping to the photo's edges and centre lines and to other logos' edges and centres, with pink guide lines; Alt turns it off.
- Shift while dragging moves in a straight line (horizontal or vertical).
- New buttons: Căn giữa (centre the logo block), Thẳng hàng (one horizontal line), Cách đều (equal gaps).
