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

# Số luồng tối đa cho bước mã hoá video. Máy chủ chia sẻ (Streamlit Cloud) có RAM nhỏ; x264 mặc định
# dùng số luồng theo số nhân CPU nhìn thấy, mỗi luồng giữ thêm khung hình trong bộ nhớ.
VIDEO_THREADS = 2


class FFmpegError(Exception):
    pass


class FFmpegKilled(FFmpegError):
    """FFmpeg bị hệ điều hành dừng bằng signal (thường là SIGKILL do hết RAM). Chạy lại sẽ không khá hơn."""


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
    if result.returncode < 0:
        # Trên Linux, returncode âm = tiến trình bị signal dừng (-9 = SIGKILL, thường do OOM killer).
        raise FFmpegKilled(
            f"FFmpeg bị hệ thống dừng (signal {-result.returncode}), có thể do thiếu RAM. "
            "Hãy thử file nhỏ hơn hoặc chạy ứng dụng trên máy có nhiều RAM hơn."
        )
    if result.returncode != 0:
        raise FFmpegError(result.stderr.decode(errors="replace").strip() or "FFmpeg lỗi không rõ nguyên nhân.")
    return result.stdout


def is_video_name(name, mime_type=""):
    if (mime_type or "").startswith("video"):
        return True
    return Path(name).suffix.lower() in VIDEO_EXTS


# --- BỐ CỤC LOGO ---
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


def boxes_to_placements(logos, logo_sizes, reference_size):
    """
    Đổi vị trí người dùng kéo-thả trên ảnh mẫu sang pixel trên ảnh mẫu.

    Mỗi logo có "box" = {"x", "y", "w"}: góc trên-trái và bề rộng, tính theo tỉ lệ ảnh mẫu
    (x, w theo chiều rộng; y theo chiều cao). Chiều cao suy ra từ tỉ lệ khung của logo
    (sau khi bỏ viền trong suốt). Trả về list (w, h, x, y) pixel.
    """
    rw, rh = reference_size
    result = []
    for logo, (lw, lh) in zip(logos, logo_sizes):
        box = logo["box"]
        w = max(box["w"], 0.005) * rw
        h = w * lh / lw
        result.append((_even(w), _even(h), int(round(box["x"] * rw)), int(round(box["y"] * rh))))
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


def fit_layout_to(placements, reference_size, target_size):
    """
    Đóng "con dấu" logo của ảnh mẫu lên một ảnh khác.

    Toàn bộ các logo (đã xếp trên ảnh mẫu reference_size) được coi là một khối cố định: giữ nguyên
    kích thước tương đối và khoảng cách giữa các logo, chỉ phóng to/thu nhỏ đều theo ảnh đích
    (hệ số = min(rộng đích / rộng mẫu, cao đích / cao mẫu), để khối luôn vừa ảnh).
    Khối bám theo cùng một mép như trên ảnh mẫu: gần mép trên thì cách mép trên một khoảng tỉ lệ,
    gần mép dưới thì bám mép dưới; theo chiều ngang: bám trái / giữa / phải tương tự.
    """
    (rw, rh), (tw, th) = reference_size, target_size
    if (rw, rh) == (tw, th) or not placements:
        return placements
    scale = min(tw / rw, th / rh)
    left = min(x for _, _, x, _ in placements)
    top = min(y for _, _, _, y in placements)
    right = max(x + w for w, _, x, _ in placements)
    bottom = max(y + h for _, h, _, y in placements)

    def anchor(start, end, ref_len, target_len):
        centre = (start + end) / 2
        size = (end - start) * scale
        if centre < ref_len / 3:                 # bám mép trái / trên
            return start * scale
        if centre > ref_len * 2 / 3:             # bám mép phải / dưới
            return target_len - (ref_len - end) * scale - size
        return centre / ref_len * target_len - size / 2   # giữ vị trí giữa

    new_left = anchor(left, right, rw, tw)
    new_top = anchor(top, bottom, rh, th)
    return [(_even(w * scale), _even(h * scale),
             int(round(new_left + (x - left) * scale)), int(round(new_top + (y - top) * scale)))
            for w, h, x, y in placements]


def get_ffmpeg_filter(media_path, logos, reference_size=None):
    """
    Đọc kích thước file nền và các logo, tính bố cục, trả về filter_complex.

    reference_size: kích thước ảnh mẫu (ảnh đầu tiên, nơi người dùng kéo-thả logo). Bố cục logo trên
    ảnh mẫu được đóng y hệt (như một con dấu, co giãn theo ảnh) lên file này. Bỏ trống = chính file này
    là ảnh mẫu.
    """
    if not logos:
        raise ValueError("Cần ít nhất một logo.")
    size = frame_size(media_path)
    reference = tuple(reference_size) if reference_size else size
    infos = [logo_info(logo["path"]) for logo in logos]
    placements = boxes_to_placements(logos, [(w, h) for w, h, _ in infos], reference)
    placements = fit_layout_to(placements, reference, size)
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


def process_image_to_file(image_path, output_path, logos, reference_size=None):
    """Đóng các logo lên ảnh: đọc từ file đĩa, ghi ra file đĩa.

    logos: list dict gồm "path" và thông số vị trí/kích thước của từng logo.
    """
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
        "-i", image_path,
        *_logo_inputs(logos),
        "-filter_complex", get_ffmpeg_filter(image_path, logos, reference_size),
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


def process_video_to_file(input_path, output_path, logos, reference_size=None):
    """
    Đóng logo lên video, xuất MP4 (H.264 CRF 21, yuv420p, faststart).
    Âm thanh được copy nguyên bản; nếu codec âm thanh không chứa được trong MP4 thì chuyển sang AAC.
    Số luồng được giới hạn (VIDEO_THREADS) để không vượt RAM trên máy chủ nhỏ.
    """
    filter_complex = get_ffmpeg_filter(input_path, logos, reference_size)

    def build(audio_args):
        return [
            "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
            "-filter_threads", "1", "-filter_complex_threads", "1",
            "-i", input_path,
            *_logo_inputs(logos),
            "-filter_complex", filter_complex,
            "-map", "[out]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-threads", str(VIDEO_THREADS),
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            *audio_args,
            output_path,
        ]

    try:
        _run(build(["-c:a", "copy"]), VIDEO_TIMEOUT)
    except FFmpegKilled:
        # Bị hệ thống dừng (hết RAM): chạy lại bằng AAC cũng không giúp được gì.
        raise
    except FFmpegError as copy_error:
        if "quá thời gian" in str(copy_error):
            raise
        _run(build(["-c:a", "aac", "-b:a", "192k"]), VIDEO_TIMEOUT)
    return output_path


def editor_background_jpeg(path, timestamp=None, max_width=1200):
    """Ảnh nền cho trình kéo-thả: 1 khung hình (thu nhỏ, chưa có logo) dạng JPEG bytes."""
    cmd = ["ffmpeg", "-y", "-nostdin", "-loglevel", "error"]
    if timestamp:
        cmd += ["-ss", str(timestamp)]
    cmd += ["-i", path, "-frames:v", "1", "-vf", f"scale='min({max_width},iw)':-2",
            "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "4", "pipe:1"]
    data = _run(cmd, PREVIEW_TIMEOUT, capture_stdout=True)
    if not data:
        raise FFmpegError("Không có khung hình tại thời điểm này. Hãy chọn thời điểm nhỏ hơn.")
    return data


def editor_logo_png(path, max_side=480):
    """Logo cho trình kéo-thả: đã bỏ viền trong suốt, thu nhỏ, dạng PNG bytes."""
    width, height, crop = logo_info(path)
    scale = min(1.0, max_side / max(width, height))
    vf = f"crop={crop[0]}:{crop[1]}:{crop[2]}:{crop[3]}," if crop else ""
    vf += f"scale={_even(width * scale)}:{_even(height * scale)}"
    cmd = ["ffmpeg", "-y", "-nostdin", "-loglevel", "error", "-i", path, "-frames:v", "1",
           "-vf", vf, "-f", "image2pipe", "-vcodec", "png", "pipe:1"]
    return _run(cmd, PREVIEW_TIMEOUT, capture_stdout=True)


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