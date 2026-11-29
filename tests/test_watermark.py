import json
import subprocess
from pathlib import Path

import pytest

import watermark as wm

ROOT = Path(__file__).resolve().parent.parent
LOGO = str(ROOT / "logo-01.png")
CONFIG = {"logo_scale_ratio": 0.3, "x_ratio": 0.5, "x_offset_px": 0, "y_ratio": 0.05, "y_offset_px": 0}


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True)


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return json.loads(out)["streams"]


def video_stream(path):
    return next(s for s in probe(path) if s["codec_type"] == "video")


@pytest.fixture
def odd_jpg(tmp_path):
    p = tmp_path / "odd.jpg"
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=641x361", "-frames:v", "1", str(p))
    return str(p)


def make_video(tmp_path, audio_codec, ext, duration=2):
    p = tmp_path / f"clip_{audio_codec}.{ext}"
    ffmpeg("-f", "lavfi", "-i", f"testsrc=size=320x240:d={duration}",
           "-f", "lavfi", "-i", f"sine=d={duration}",
           "-c:v", "mpeg4", "-c:a", audio_codec, str(p))
    return str(p)


# --- filter ---

def test_filter_contains_offsets_and_label():
    f = wm.get_ffmpeg_filter({**CONFIG, "x_offset_px": -15, "y_offset_px": 20})
    assert "overlay=(W-w)*0.5-15:(H-h)*0.05+20[out]" in f
    assert f.startswith("[1:v]scale=")


# --- images ---

@pytest.mark.parametrize("ext", [".jpg", ".png", ".webp"])
def test_image_keeps_size_and_format(tmp_path, odd_jpg, ext):
    out = tmp_path / f"out{ext}"
    wm.process_image_to_file(odd_jpg, str(out), LOGO, CONFIG)
    s = video_stream(out)
    assert (s["width"], s["height"]) == (641, 361)
    assert s["codec_name"] == {".jpg": "mjpeg", ".png": "png", ".webp": "webp"}[ext]


def test_webp_uses_high_quality(tmp_path, odd_jpg):
    assert wm.image_encoder_args("x.webp") == ["-c:v", "libwebp", "-quality", "95"]
    default = tmp_path / "default.webp"
    ours = tmp_path / "ours.webp"
    ffmpeg("-i", odd_jpg, str(default))
    wm.process_image_to_file(odd_jpg, str(ours), LOGO, CONFIG)
    # chất lượng 95 cho file lớn hơn mặc định (75) rõ rệt
    assert ours.stat().st_size > default.stat().st_size


def test_exif_rotation_is_applied(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    src = tmp_path / "rot6.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # xoay 90° theo chiều kim đồng hồ khi hiển thị
    Image.new("RGB", (400, 200), "red").save(src, exif=exif)

    out = tmp_path / "out.png"
    wm.process_image_to_file(str(src), str(out), LOGO, CONFIG)
    s = video_stream(out)
    assert (s["width"], s["height"]) == (200, 400)


def test_preview_image_returns_png(odd_jpg):
    data = wm.preview_image_pipe(odd_jpg, LOGO, CONFIG)
    assert data.startswith(b"\x89PNG")


def test_broken_image_raises(tmp_path):
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"not an image")
    with pytest.raises(wm.FFmpegError):
        wm.process_image_to_file(str(bad), str(tmp_path / "o.jpg"), LOGO, CONFIG)


# --- videos ---

def test_video_copies_compatible_audio(tmp_path):
    src = make_video(tmp_path, "aac", "mp4")
    out = tmp_path / "out.mp4"
    wm.process_video_to_file(src, str(out), LOGO, CONFIG)
    codecs = {s["codec_type"]: s["codec_name"] for s in probe(out)}
    assert codecs == {"video": "h264", "audio": "aac"}


@pytest.mark.parametrize("audio_codec", ["wmav2", "adpcm_ms"])
def test_video_falls_back_to_aac_when_copy_impossible(tmp_path, audio_codec):
    src = make_video(tmp_path, audio_codec, "avi")
    out = tmp_path / "out.mp4"
    wm.process_video_to_file(src, str(out), LOGO, CONFIG)
    codecs = {s["codec_type"]: s["codec_name"] for s in probe(out)}
    assert codecs == {"video": "h264", "audio": "aac"}


def test_video_without_audio(tmp_path):
    src = tmp_path / "silent.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x240:d=1", "-c:v", "libx264", str(src))
    out = tmp_path / "out.mp4"
    wm.process_video_to_file(str(src), str(out), LOGO, CONFIG)
    assert [s["codec_type"] for s in probe(out)] == ["video"]


def test_duration_and_frame_extraction(tmp_path):
    src = make_video(tmp_path, "aac", "mp4", duration=3)
    assert wm.get_video_duration(src) == pytest.approx(3, abs=0.2)
    assert wm.extract_frame_fast_seek(src, 1, LOGO, CONFIG).startswith(b"\x89PNG")


def test_frame_past_end_raises_instead_of_empty(tmp_path):
    src = make_video(tmp_path, "aac", "mp4", duration=2)
    with pytest.raises(wm.FFmpegError):
        wm.extract_frame_fast_seek(src, 30, LOGO, CONFIG)


def test_duration_of_non_video_is_none(tmp_path):
    bad = tmp_path / "x.mp4"
    bad.write_bytes(b"nope")
    assert wm.get_video_duration(str(bad)) is None


# --- helpers ---

def test_timeout_raises_ffmpeg_error():
    with pytest.raises(wm.FFmpegError, match="quá thời gian"):
        wm._run(["sleep", "5"], timeout=0.2)


@pytest.mark.parametrize("name,expected", [
    ("photo.jpg", "photo.jpg"),
    ("../../etc/evil.jpg", "evil.jpg"),
    ("C:\\Users\\a\\pic.png", "pic.png"),
    ('we:ird*na?me".png', "we_ird_na_me_.png"),
    ("...", "file"),
])
def test_safe_archive_name(name, expected):
    assert wm.safe_archive_name(name) == expected


def test_archive_names_are_unique_and_videos_become_mp4():
    seen = {}
    names = [
        wm.archive_name_for("a.jpg", False, seen),
        wm.archive_name_for("a.jpg", False, seen),
        wm.archive_name_for("clip.mov", True, seen),
        wm.archive_name_for("../clip.avi", True, seen),
    ]
    assert names == ["watermarked_a.jpg", "watermarked_a_1.jpg", "watermarked_clip.mp4", "watermarked_clip_1.mp4"]


@pytest.mark.parametrize("name,mime,expected", [
    ("a.MP4", "", True), ("a.mov", "", True), ("a.jpg", "image/jpeg", False), ("noext", "video/mp4", True),
])
def test_is_video_name(name, mime, expected):
    assert wm.is_video_name(name, mime) is expected
