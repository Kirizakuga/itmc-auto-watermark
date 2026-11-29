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
