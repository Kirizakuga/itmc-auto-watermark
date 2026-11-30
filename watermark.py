"""
Lõi xử lý watermark bằng FFmpeg (không phụ thuộc Streamlit, để test được độc lập).
"""
import os
import re
import subprocess
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}

# Giới hạn thời gian cho mỗi lệnh FFmpeg (giây) để một file lỗi không treo cả phiên.
IMAGE_TIMEOUT = 120
PREVIEW_TIMEOUT = 60
PROBE_TIMEOUT = 30
VIDEO_TIMEOUT = 2 * 60 * 60

class FFmpegError(Exception):
    pass


def _run(cmd, timeout, capture_stdout=False):
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE if capture_stdout else subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise FFmpegError(f"FFmpeg quá thời gian cho phép ({timeout}s).")
    if result.returncode != 0:
        raise FFmpegError(result.stderr.decode(errors="replace").strip() or "FFmpeg lỗi không rõ nguyên nhân.")
    return result.stdout


def is_video_name(name, mime_type=""):
    if (mime_type or "").startswith("video"):
        return True
    return Path(name).suffix.lower() in VIDEO_EXTS


# --- BỐ CỤC LOGO ---
# Khoảng cách từ mép ảnh tới logo, và giữa các logo cùng hàng: tỉ lệ theo cạnh ngắn của ảnh.
MARGIN_RATIO = 0.03
GAP_RATIO = 0.02

_SIZE_RE = re.compile(r"\bs:(\d+)x(\d+)\b")


def frame_size(path):
    """
    Kích thước (rộng, cao) của khung hình sau khi FFmpeg tự xoay (EXIF của ảnh, rotation của video),
    tức đúng kích thước mà filter nhìn thấy. Đọc bằng filter showinfo trên frame đầu tiên.
    """
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "info",
           "-i", path, "-vf", "showinfo", "-frames:v", "1", "-f", "null", "-"]
    try:
        result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=PROBE_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise FFmpegError(f"Không đọc được kích thước file (quá {PROBE_TIMEOUT}s).")
    match = _SIZE_RE.search(result.stderr.decode(errors="replace"))
    if not match:
        raise FFmpegError(result.stderr.decode(errors="replace").strip() or "Không đọc được kích thước file.")
    return int(match.group(1)), int(match.group(2))


_BBOX_RE = re.compile(r"\bx1:(\d+) x2:(\d+) y1:(\d+) y2:(\d+)")
_logo_info_cache = {}


def visible_box(path):
    """
    Vùng có hình (không trong suốt hoàn toàn) của ảnh PNG: (w, h, x, y), hoặc None nếu ảnh không có
    kênh alpha / không đọc được. Dùng để bỏ phần viền trong suốt quanh logo.
    """
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-i", path,
           "-vf", "alphaextract,bbox", "-frames:v", "1", "-f", "null", "-"]
    try:
        result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=PROBE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None
    match = _BBOX_RE.search(result.stderr.decode(errors="replace"))
    if result.returncode != 0 or not match:
        return None
    x1, x2, y1, y2 = map(int, match.groups())
    return x2 - x1 + 1, y2 - y1 + 1, x1, y1


def logo_info(path):
    """
    (rộng, cao, crop) của logo sau khi bỏ viền trong suốt; crop là (w, h, x, y) hoặc None.
    Nhớ theo (đường dẫn, thời điểm sửa, dung lượng) để cả batch chỉ đọc mỗi logo 1 lần.
    """
    st = os.stat(path)
    key = (path, st.st_mtime_ns, st.st_size)
    if key not in _logo_info_cache:
        if len(_logo_info_cache) > 256:
            _logo_info_cache.clear()
        width, height = frame_size(path)
        crop = visible_box(path)
        if crop and (crop[0], crop[1]) != (width, height):
            info = (crop[0], crop[1], crop)
        else:
            info = (width, height, None)
        _logo_info_cache[key] = info
    return _logo_info_cache[key]


def _even(value):
    return max(2, int(round(value / 2)) * 2)


def compute_layout(width, height, logos, logo_sizes):
    """
    Tính kích thước và vị trí (pixel) của từng logo trên khung hình width x height.

    - Kích thước: căn bậc hai diện tích logo = logo_scale_ratio x cạnh ngắn của ảnh, nên logo trông như
      nhau trên ảnh nhỏ/lớn, ngang/dọc, và logo dài/vuông/cao có độ lớn tương đương.
    - Vị trí: x_ratio/y_ratio (0..1) trong vùng ảnh trừ lề, nên 0 = sát lề trái/trên, 1 = sát lề phải/dưới,
      mọi logo cách mép ảnh cùng một khoảng.
    - Các logo cùng một "preset" được xếp thành một hàng ngang, cách nhau đều, căn theo mép trên
      (hàng trên), giữa (hàng giữa) hoặc mép dưới (hàng dưới).
    - Các hàng cùng dải (vd: Trên trái, Trên giữa, Trên phải) không đè lên nhau; cả dải tự thu nhỏ
      nếu không vừa chiều ngang ảnh.
    - x_offset_px/y_offset_px cộng thêm sau cùng.

    Trả về list (w, h, x, y) theo thứ tự `logos`.
    """
    short_side = min(width, height)
    margin = MARGIN_RATIO * short_side
    gap = GAP_RATIO * short_side
    usable_w = width - 2 * margin

    usable_h = height - 2 * margin
    sizes = []
    for logo, (lw, lh) in zip(logos, logo_sizes):
        # Cùng "độ lớn thị giác": căn bậc hai diện tích logo = tỉ lệ x cạnh ngắn của ảnh,
        # nên logo dài và logo vuông trông nặng như nhau; không vượt quá vùng ảnh trừ lề.
        target = logo.get("logo_scale_ratio", 0.3) * short_side
        factor = target / (lw * lh) ** 0.5
        factor = min(factor, usable_w / lw, usable_h / lh)
        sizes.append([lw * factor, lh * factor])

    def ratios(logo):
        return (min(max(logo.get("x_ratio", 0.5), 0.0), 1.0),
                min(max(logo.get("y_ratio", 0.0), 0.0), 1.0))

    # Nhóm các logo dùng cùng preset thành một hàng; logo tuỳ chỉnh (preset rỗng) đứng riêng.
    groups = {}
    for i, logo in enumerate(logos):
        key = logo.get("preset") or f"__single_{i}"
        groups.setdefault(key, []).append(i)

    # Các nhóm preset cùng một dải ngang (trên / giữa / dưới) dùng chung một dải để không đè nhau:
    # nhóm trái sát lề trái, nhóm phải sát lề phải, nhóm giữa nằm giữa nhưng bị đẩy ra nếu chạm
    # hai nhóm kia; cả dải thu nhỏ đều nếu không vừa chiều ngang ảnh.
    bands = {}
    for key, members in groups.items():
        band_key = ratios(logos[members[0]])[1] if logos[members[0]].get("preset") else key
        bands.setdefault(band_key, []).append(members)

    def row_width(members):
        return sum(sizes[i][0] for i in members) + gap * (len(members) - 1)

    placements = [None] * len(logos)
    for band_groups in bands.values():
        band_groups.sort(key=lambda m: ratios(logos[m[0]])[0])
        all_gaps = sum(gap * (len(m) - 1) for m in band_groups) + gap * (len(band_groups) - 1)
        total = sum(row_width(m) for m in band_groups) + gap * (len(band_groups) - 1)
        if total > usable_w:
            # Chỉ thu nhỏ logo, khoảng cách giữ nguyên
            shrink = (usable_w - all_gaps) / (total - all_gaps)
            for m in band_groups:
                for i in m:
                    sizes[i][0] *= shrink
                    sizes[i][1] *= shrink

        # Vị trí x mong muốn của từng nhóm, rồi đẩy sang phải để nhóm sau không đè nhóm trước,
        # và kéo về trái nếu tràn lề phải.
        starts = [margin + (usable_w - row_width(m)) * ratios(logos[m[0]])[0] for m in band_groups]
        for k in range(1, len(band_groups)):
            prev_end = starts[k - 1] + row_width(band_groups[k - 1])
            starts[k] = max(starts[k], prev_end + gap)
        limit = width - margin
        for k in range(len(band_groups) - 1, -1, -1):
            starts[k] = min(starts[k], limit - row_width(band_groups[k]))
            limit = starts[k] - gap

        for members, x in zip(band_groups, starts):
            y_ratio = ratios(logos[members[0]])[1]
            for i in members:
                w, h = sizes[i]
                y = margin + (usable_h - h) * y_ratio
                placements[i] = (w, h, x, y)
                x += w + gap

    result = []
    for logo, (w, h, x, y) in zip(logos, placements):
        result.append((
            _even(w), _even(h),
            int(round(x)) + int(logo.get("x_offset_px", 0)),
            int(round(y)) + int(logo.get("y_offset_px", 0)),
        ))
    return result


def build_filter(placements, crops=None):
    """
    filter_complex từ kết quả compute_layout. [0:v] là ảnh nền/video, [1:v], [2:v], ... là các logo;
    logo sau nằm đè lên logo trước. crops (tuỳ chọn): viền trong suốt cần cắt bỏ của từng logo.
    Đầu ra là [out].
    """
    if not placements:
        raise ValueError("Cần ít nhất một logo.")
    crops = crops or [None] * len(placements)
    parts = []
    current = "[0:v]"
    for i, ((w, h, x, y), crop) in enumerate(zip(placements, crops)):
        out = "[out]" if i == len(placements) - 1 else f"[v{i}]"
        crop_filter = f"crop={crop[0]}:{crop[1]}:{crop[2]}:{crop[3]}," if crop else ""
        parts.append(f"[{i + 1}:v]{crop_filter}scale={w}:{h}[logo{i}]")
        parts.append(f"{current}[logo{i}]overlay={x}:{y}{out}")
        current = out
    return ";".join(parts)


def get_ffmpeg_filter(media_path, logos):
    """Đọc kích thước file nền và các logo, tính bố cục, trả về filter_complex."""
    if not logos:
        raise ValueError("Cần ít nhất một logo.")
    width, height = frame_size(media_path)
    infos = [logo_info(logo["path"]) for logo in logos]
    placements = compute_layout(width, height, logos, [(w, h) for w, h, _ in infos])
    return build_filter(placements, [crop for _, _, crop in infos])


def _logo_inputs(logos):
    args = []
    for logo in logos:
        args += ["-i", logo["path"]]
    return args


def image_encoder_args(output_path):
    """Tham số encoder theo định dạng đầu ra, giữ chất lượng cao cho từng loại."""
    ext = Path(output_path).suffix.lower()
    if ext in (".jpg", ".jpeg"):
        return ["-q:v", "2"]
    if ext == ".webp":
        return ["-c:v", "libwebp", "-quality", "95"]
    return []  # PNG: không mất dữ liệu


def process_image_to_file(image_path, output_path, logos):
    """Đóng các logo lên ảnh: đọc từ file đĩa, ghi ra file đĩa.

    logos: list dict gồm "path" và thông số vị trí/kích thước của từng logo.
    """
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
        "-i", image_path,
        *_logo_inputs(logos),
        "-filter_complex", get_ffmpeg_filter(image_path, logos),
        "-map", "[out]",
        "-frames:v", "1", "-update", "1",
        *image_encoder_args(output_path),
        output_path,
    ]
    _run(cmd, IMAGE_TIMEOUT)
    return output_path


def preview_image_pipe(image_path, logos):
    """Preview nhanh 1 ảnh, trả về PNG bytes."""
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
        "-i", image_path,
        *_logo_inputs(logos),
        "-filter_complex", get_ffmpeg_filter(image_path, logos),
        "-map", "[out]",
        "-frames:v", "1",
        "-f", "image2pipe", "-vcodec", "png",
        "pipe:1",
    ]
    data = _run(cmd, PREVIEW_TIMEOUT, capture_stdout=True)
    if not data:
        raise FFmpegError("Không tạo được ảnh preview.")
    return data


def process_video_to_file(input_path, output_path, logos):
    """
    Đóng logo lên video, xuất MP4 (H.264 CRF 20, yuv420p, faststart).
    Âm thanh được copy nguyên bản; nếu codec âm thanh không chứa được trong MP4 thì chuyển sang AAC.
    """
    filter_complex = get_ffmpeg_filter(input_path, logos)

    def build(audio_args):
        return [
            "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
            "-i", input_path,
            *_logo_inputs(logos),
            "-filter_complex", filter_complex,
            "-map", "[out]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            *audio_args,
            output_path,
        ]

    try:
        _run(build(["-c:a", "copy"]), VIDEO_TIMEOUT)
    except FFmpegError as copy_error:
        if "quá thời gian" in str(copy_error):
            raise
        _run(build(["-c:a", "aac", "-b:a", "192k"]), VIDEO_TIMEOUT)
    return output_path


def get_video_duration(video_path):
    """Độ dài video (giây) qua ffprobe, hoặc None nếu không đọc được."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_path,
    ]
    try:
        return float(_run(cmd, PROBE_TIMEOUT, capture_stdout=True).decode().strip())
    except (FFmpegError, ValueError):
        return None


def extract_frame_fast_seek(video_path, timestamp, logos):
    """Trích 1 frame tại timestamp (seek nhanh trước -i), đã đóng logo, trả về PNG bytes."""
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
        "-ss", str(timestamp),
        "-i", video_path,
        *_logo_inputs(logos),
        "-filter_complex", get_ffmpeg_filter(video_path, logos),
        "-map", "[out]",
        "-frames:v", "1",
        "-f", "image2pipe", "-vcodec", "png",
        "pipe:1",
    ]
    data = _run(cmd, PREVIEW_TIMEOUT, capture_stdout=True)
    if not data:
        # FFmpeg thoát bình thường nhưng không có frame (vd: timestamp vượt quá độ dài video)
        raise FFmpegError("Không có khung hình tại thời điểm này. Hãy chọn thời điểm nhỏ hơn.")
    return data


_UNSAFE_CHARS = re.compile(r'[\x00-\x1f<>:"/\\|?*]')


def safe_archive_name(name):
    """
    Tên file an toàn để đặt trong ZIP: bỏ phần đường dẫn (chống zip-slip khi giải nén)
    và thay ký tự không hợp lệ trên Windows.
    """
    base = re.split(r"[\\/]", name)[-1]
    base = _UNSAFE_CHARS.sub("_", base).strip(" .")
    return base or "file"


def archive_name_for(original_name, is_video, seen_names):
    """Tên trong ZIP: 'watermarked_<tên>', video đổi đuôi .mp4, trùng tên thì thêm số."""
    clean = safe_archive_name(original_name)
    if is_video:
        clean = Path(clean).stem + ".mp4"
    count = seen_names.get(clean, 0)
    seen_names[clean] = count + 1
    if count:
        return f"watermarked_{Path(clean).stem}_{count}{Path(clean).suffix}"
    return f"watermarked_{clean}"
