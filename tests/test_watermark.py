import json
import subprocess
from pathlib import Path

import pytest

import watermark as wm

ROOT = Path(__file__).resolve().parent.parent
LOGO = str(ROOT / "logo-01.png")
CONFIG = {"logo_scale_ratio": 0.3, "x_ratio": 0.5, "x_offset_px": 0, "y_ratio": 0.05, "y_offset_px": 0}
LOGOS = [{"path": LOGO, **CONFIG}]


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

def L(**kw):
    base = {"logo_scale_ratio": 0.3, "x_ratio": 0.5, "y_ratio": 0.0, "x_offset_px": 0, "y_offset_px": 0}
    return {**base, **kw}


def test_size_follows_the_image_not_the_logo_file():
    # Cùng tỉ lệ 0.3 -> cùng tỉ lệ so với ảnh, dù logo gốc 100px hay 2000px, ảnh nhỏ hay lớn
    for logo_px in (100, 2000):
        for (W, H) in ((640, 480), (4000, 3000)):
            (w, h, _, _), = wm.compute_layout(W, H, [L()], [(logo_px, logo_px)])
            assert abs(w - 0.3 * H) <= 2 and abs(h - 0.3 * H) <= 2


def test_wide_and_square_logos_get_the_same_visual_weight():
    (w1, h1, _, _), (w2, h2, _, _) = wm.compute_layout(
        1920, 1080, [L(x_ratio=0.0), L(x_ratio=1.0)], [(400, 100), (200, 200)])
    assert abs((w1 * h1) ** 0.5 - (w2 * h2) ** 0.5) <= 4


def test_same_margin_from_every_edge_whatever_the_logo_shape():
    W, H = 1920, 1080
    m = round(wm.MARGIN_RATIO * H)
    corners = [L(x_ratio=0.0, y_ratio=0.0), L(x_ratio=1.0, y_ratio=0.0),
               L(x_ratio=0.0, y_ratio=1.0), L(x_ratio=1.0, y_ratio=1.0)]
    shapes = [(600, 150), (150, 400), (300, 300), (900, 200)]
    for (w, h, x, y), c in zip(wm.compute_layout(W, H, corners, shapes), corners):
        if c["x_ratio"] == 0.0:
            assert abs(x - m) <= 2
        else:
            assert abs((W - (x + w)) - m) <= 2
        if c["y_ratio"] == 0.0:
            assert abs(y - m) <= 2
        else:
            assert abs((H - (y + h)) - m) <= 2


def test_same_preset_logos_form_an_aligned_row_without_overlap():
    W, H = 1920, 1080
    logos = [L(preset="Trên giữa") for _ in range(4)]
    shapes = [(600, 150), (300, 300), (150, 400), (500, 500)]
    boxes = wm.compute_layout(W, H, logos, shapes)
    m = round(wm.MARGIN_RATIO * H)
    assert all(abs(y - m) <= 2 for _, _, _, y in boxes)            # cùng mép trên
    for (w, _, x, _), (_, _, nx, _) in zip(boxes, boxes[1:]):
        assert nx > x + w                                          # không chồng nhau
    left = boxes[0][2]
    right = W - (boxes[-1][2] + boxes[-1][0])
    assert abs(left - right) <= 3                                  # cả hàng nằm giữa


def test_bottom_row_aligns_bottom_edges():
    W, H = 1920, 1080
    boxes = wm.compute_layout(W, H, [L(preset="Dưới phải", x_ratio=1.0, y_ratio=1.0)] * 3,
                              [(600, 150), (300, 300), (150, 400)])
    m = round(wm.MARGIN_RATIO * H)
    assert all(abs(H - (y + h) - m) <= 2 for w, h, x, y in boxes)
    assert abs(W - (boxes[-1][2] + boxes[-1][0]) - m) <= 2         # hàng sát lề phải


@pytest.mark.parametrize("W,H", [(1920, 1080), (1080, 1920), (640, 480)])
def test_left_centre_right_on_same_edge_never_overlap(W, H):
    logos = [L(preset="Trên trái", x_ratio=0.0), L(preset="Trên giữa", x_ratio=0.5), L(preset="Trên giữa", x_ratio=0.5),
             L(preset="Trên phải", x_ratio=1.0)]
    shapes = [(600, 150), (2885, 655), (300, 300), (300, 300)]
    boxes = sorted(wm.compute_layout(W, H, logos, shapes), key=lambda b: b[2])
    m = wm.MARGIN_RATIO * min(W, H)
    for (w, _, x, _), (_, _, nx, _) in zip(boxes, boxes[1:]):
        assert nx >= x + w                                         # không đè nhau
    assert boxes[0][2] >= m - 2 and boxes[-1][2] + boxes[-1][0] <= W - m + 2   # trong lề


def test_row_too_wide_shrinks_to_fit_inside_margins():
    W, H = 640, 480
    boxes = wm.compute_layout(W, H, [L(preset="Trên giữa", logo_scale_ratio=0.8)] * 6, [(300, 300)] * 6)
    m = wm.MARGIN_RATIO * H
    assert boxes[0][2] >= m - 2
    assert boxes[-1][2] + boxes[-1][0] <= W - m + 2


def test_custom_logos_are_not_grouped_and_offsets_apply():
    boxes = wm.compute_layout(1000, 1000, [L(x_ratio=0.0, x_offset_px=7, y_offset_px=-3), L(x_ratio=0.0)],
                              [(100, 100), (100, 100)])
    assert boxes[0][2] == boxes[1][2] + 7 and boxes[0][3] == boxes[1][3] - 3


def test_logo_bigger_than_image_is_capped():
    (w, h, x, y), = wm.compute_layout(640, 480, [L(logo_scale_ratio=0.8)], [(2935, 703)])
    assert w <= 640 - 2 * wm.MARGIN_RATIO * 480 + 2 and x >= 0


def test_build_filter_chains_logos_with_crop():
    f = wm.build_filter([(100, 50, 10, 20), (60, 60, 300, 20)], [(80, 40, 5, 6), None])
    assert f.split(";") == [
        "[1:v]crop=80:40:5:6,scale=100:50[logo0]",
        "[0:v][logo0]overlay=10:20[v0]",
        "[2:v]scale=60:60[logo1]",
        "[v0][logo1]overlay=300:20[out]",
    ]


def test_filter_needs_a_logo():
    with pytest.raises(ValueError):
        wm.build_filter([])


def test_transparent_padding_is_trimmed(tmp_path):
    padded = tmp_path / "padded.png"
    ffmpeg("-f", "lavfi", "-i", "color=c=black@0.0:s=800x800,format=rgba",
           "-f", "lavfi", "-i", "color=c=red:s=300x200",
           "-filter_complex", "[0][1]overlay=400:500,format=rgba", "-frames:v", "1", str(padded))
    assert wm.logo_info(str(padded)) == (300, 200, (300, 200, 400, 500))
    assert wm.logo_info(LOGO)[:2] == (2885, 655)   # logo mặc định có viền trong suốt


def test_frame_size_follows_exif_rotation(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    src = tmp_path / "rot.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (400, 200), "red").save(src, exif=exif)
    assert wm.frame_size(str(src)) == (200, 400)


# --- images ---

@pytest.mark.parametrize("ext", [".jpg", ".png", ".webp"])
def test_image_keeps_size_and_format(tmp_path, odd_jpg, ext):
    out = tmp_path / f"out{ext}"
    wm.process_image_to_file(odd_jpg, str(out), LOGOS)
    s = video_stream(out)
    assert (s["width"], s["height"]) == (641, 361)
    assert s["codec_name"] == {".jpg": "mjpeg", ".png": "png", ".webp": "webp"}[ext]


def test_webp_uses_high_quality(tmp_path, odd_jpg):
    assert wm.image_encoder_args("x.webp") == ["-c:v", "libwebp", "-quality", "95"]
    default = tmp_path / "default.webp"
    ours = tmp_path / "ours.webp"
    ffmpeg("-i", odd_jpg, str(default))
    wm.process_image_to_file(odd_jpg, str(ours), LOGOS)
    # chất lượng 95 cho file lớn hơn mặc định (75) rõ rệt
    assert ours.stat().st_size > default.stat().st_size


def test_exif_rotation_is_applied(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    src = tmp_path / "rot6.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # xoay 90° theo chiều kim đồng hồ khi hiển thị
    Image.new("RGB", (400, 200), "red").save(src, exif=exif)

    out = tmp_path / "out.png"
    wm.process_image_to_file(str(src), str(out), LOGOS)
    s = video_stream(out)
    assert (s["width"], s["height"]) == (200, 400)


def test_preview_image_returns_png(odd_jpg):
    data = wm.preview_image_pipe(odd_jpg, LOGOS)
    assert data.startswith(b"\x89PNG")


def test_broken_image_raises(tmp_path):
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"not an image")
    with pytest.raises(wm.FFmpegError):
        wm.process_image_to_file(str(bad), str(tmp_path / "o.jpg"), LOGOS)


# --- videos ---

def test_video_copies_compatible_audio(tmp_path):
    src = make_video(tmp_path, "aac", "mp4")
    out = tmp_path / "out.mp4"
    wm.process_video_to_file(src, str(out), LOGOS)
    codecs = {s["codec_type"]: s["codec_name"] for s in probe(out)}
    assert codecs == {"video": "h264", "audio": "aac"}


@pytest.mark.parametrize("audio_codec", ["wmav2", "adpcm_ms"])
def test_video_falls_back_to_aac_when_copy_impossible(tmp_path, audio_codec):
    src = make_video(tmp_path, audio_codec, "avi")
    out = tmp_path / "out.mp4"
    wm.process_video_to_file(src, str(out), LOGOS)
    codecs = {s["codec_type"]: s["codec_name"] for s in probe(out)}
    assert codecs == {"video": "h264", "audio": "aac"}


def test_video_without_audio(tmp_path):
    src = tmp_path / "silent.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x240:d=1", "-c:v", "libx264", str(src))
    out = tmp_path / "out.mp4"
    wm.process_video_to_file(str(src), str(out), LOGOS)
    assert [s["codec_type"] for s in probe(out)] == ["video"]


def test_duration_and_frame_extraction(tmp_path):
    src = make_video(tmp_path, "aac", "mp4", duration=3)
    assert wm.get_video_duration(src) == pytest.approx(3, abs=0.2)
    assert wm.extract_frame_fast_seek(src, 1, LOGOS).startswith(b"\x89PNG")


def test_frame_past_end_raises_instead_of_empty(tmp_path):
    src = make_video(tmp_path, "aac", "mp4", duration=2)
    with pytest.raises(wm.FFmpegError):
        wm.extract_frame_fast_seek(src, 30, LOGOS)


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


# --- multiple logos ---

def solid_png(tmp_path, name, color, size="100x100"):
    p = tmp_path / name
    ffmpeg("-f", "lavfi", "-i", f"color=c={color}:s={size}", "-frames:v", "1", str(p))
    return str(p)


def test_two_logos_land_in_their_own_corners(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    bg = solid_png(tmp_path, "bg.png", "black", "400x300")
    red = solid_png(tmp_path, "red.png", "red")
    blue = solid_png(tmp_path, "blue.png", "blue")
    logos = [
        {"path": red, "logo_scale_ratio": 0.5, "x_ratio": 0.0, "y_ratio": 0.0},   # trên-trái
        {"path": blue, "logo_scale_ratio": 0.5, "x_ratio": 1.0, "y_ratio": 1.0},  # dưới-phải
    ]
    out = tmp_path / "out.png"
    wm.process_image_to_file(bg, str(out), logos)
    im = Image.open(out).convert("RGB")
    assert im.size == (400, 300)
    r, g, b = im.getpixel((20, 20))
    assert r > 200 and b < 50          # logo đỏ ở góc trên-trái
    r, g, b = im.getpixel((380, 280))
    assert b > 200 and r < 50          # logo xanh ở góc dưới-phải
    assert im.getpixel((200, 150)) == (0, 0, 0)  # giữa ảnh không bị đè


def test_later_logo_is_drawn_on_top(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    bg = solid_png(tmp_path, "bg.png", "black", "200x200")
    red = solid_png(tmp_path, "red.png", "red")
    blue = solid_png(tmp_path, "blue.png", "blue")
    same_spot = {"logo_scale_ratio": 1.0, "x_ratio": 0.5, "y_ratio": 0.5}
    out = tmp_path / "out.png"
    wm.process_image_to_file(bg, str(out), [{"path": red, **same_spot}, {"path": blue, **same_spot}])
    r, g, b = Image.open(out).convert("RGB").getpixel((100, 100))
    assert b > 200 and r < 50


def test_video_and_preview_with_three_logos(tmp_path):
    src = make_video(tmp_path, "aac", "mp4")
    logos = [
        {"path": LOGO, **CONFIG},
        {"path": solid_png(tmp_path, "a.png", "red"), "x_ratio": 0.0, "y_ratio": 1.0, "logo_scale_ratio": 0.3},
        {"path": solid_png(tmp_path, "b.png", "blue"), "x_ratio": 1.0, "y_ratio": 1.0, "logo_scale_ratio": 0.3},
    ]
    out = tmp_path / "out.mp4"
    wm.process_video_to_file(src, str(out), logos)
    assert video_stream(out)["codec_name"] == "h264"
    assert wm.extract_frame_fast_seek(src, 1, logos).startswith(b"\x89PNG")
