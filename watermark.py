"""
Lõi xử lý watermark bằng FFmpeg (không phụ thuộc Streamlit, để test được độc lập).
"""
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


def get_ffmpeg_filter(config):
    """
    Tạo chuỗi filter_complex. [0:v] là ảnh nền/video, [1:v] là logo, đầu ra là [out].
    (FFmpeg >= 5.1 tự xoay ảnh JPEG theo EXIF trước khi vào filter.)
    """
    scale_ratio = config.get("logo_scale_ratio", 0.3)
    x_ratio = config.get("x_ratio", 0.5)
    x_offset = int(config.get("x_offset_px", 0))
    y_ratio = config.get("y_ratio", 0.05)
    y_offset = int(config.get("y_offset_px", 0))

    return (
        f"[1:v]scale=trunc(iw*{scale_ratio}/2)*2:-2[logo];"
        f"[0:v][logo]overlay=(W-w)*{x_ratio}{x_offset:+d}:(H-h)*{y_ratio}{y_offset:+d}[out]"
    )


def image_encoder_args(output_path):
    """Tham số encoder theo định dạng đầu ra, giữ chất lượng cao cho từng loại."""
    ext = Path(output_path).suffix.lower()
    if ext in (".jpg", ".jpeg"):
        return ["-q:v", "2"]
    if ext == ".webp":
        return ["-c:v", "libwebp", "-quality", "95"]
    return []  # PNG: không mất dữ liệu


def process_image_to_file(image_path, output_path, logo_path, config):
    """Đóng logo lên ảnh: đọc từ file đĩa, ghi ra file đĩa."""
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
        "-i", image_path,
        "-i", logo_path,
        "-filter_complex", get_ffmpeg_filter(config),
        "-map", "[out]",
        "-frames:v", "1", "-update", "1",
        *image_encoder_args(output_path),
        output_path,
    ]
    _run(cmd, IMAGE_TIMEOUT)
    return output_path


def preview_image_pipe(image_path, logo_path, config):
    """Preview nhanh 1 ảnh, trả về PNG bytes."""
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
        "-i", image_path,
        "-i", logo_path,
        "-filter_complex", get_ffmpeg_filter(config),
        "-map", "[out]",
        "-frames:v", "1",
        "-f", "image2pipe", "-vcodec", "png",
        "pipe:1",
    ]
    data = _run(cmd, PREVIEW_TIMEOUT, capture_stdout=True)
    if not data:
        raise FFmpegError("Không tạo được ảnh preview.")
    return data


def process_video_to_file(input_path, output_path, logo_path, config):
    """
    Đóng logo lên video, xuất MP4 (H.264 CRF 20, yuv420p, faststart).
    Âm thanh được copy nguyên bản; nếu codec âm thanh không chứa được trong MP4 thì chuyển sang AAC.
    """
    def build(audio_args):
        return [
            "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
            "-i", input_path,
            "-i", logo_path,
            "-filter_complex", get_ffmpeg_filter(config),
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


def extract_frame_fast_seek(video_path, timestamp, logo_path, config):
    """Trích 1 frame tại timestamp (seek nhanh trước -i), đã đóng logo, trả về PNG bytes."""
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-loglevel", "error",
        "-ss", str(timestamp),
        "-i", video_path,
        "-i", logo_path,
        "-filter_complex", get_ffmpeg_filter(config),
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
