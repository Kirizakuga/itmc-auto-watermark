import streamlit as st
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

from watermark import (
    FFmpegError,
    archive_name_for,
    extract_frame_fast_seek,
    get_video_duration,
    is_video_name,
    preview_image_pipe,
    process_image_to_file,
    process_video_to_file,
)

# --- ĐƯỜNG DẪN LOGO MẶC ĐỊNH ---
DEFAULT_LOGO_PATH = str(Path(__file__).resolve().parent / "logo-01.png")

# ponytail: presets hardcoded in dict, upgrade to enum/config if preset count > 10.
POSITION_PRESETS = {
    "Top-Center (Mặc định)": {"x": 0.5, "y": 0.05, "x_off": 0, "y_off": 0},
    "Top-Left":              {"x": 0.05, "y": 0.05, "x_off": 0, "y_off": 0},
    "Top-Right":             {"x": 0.95, "y": 0.05, "x_off": 0, "y_off": 0},
    "Center":                {"x": 0.5, "y": 0.5, "x_off": 0, "y_off": 0},
    "Bottom-Left":           {"x": 0.05, "y": 0.95, "x_off": 0, "y_off": 0},
    "Bottom-Center":         {"x": 0.5, "y": 0.95, "x_off": 0, "y_off": 0},
    "Bottom-Right":          {"x": 0.95, "y": 0.95, "x_off": 0, "y_off": 0},
    "Tùy chỉnh":             None,
}

# ==========================================
# GIAO DIỆN WEB (STREAMLIT)
# ==========================================
st.set_page_config(page_title="Auto Watermark Tool", layout="wide", initial_sidebar_state="collapsed")

# WCAG 3.1.1: nội dung giao diện là tiếng Việt, khai báo ngôn ngữ trang để trình đọc màn hình phát âm đúng.
st.html("<script>document.documentElement.lang = 'vi';</script>", unsafe_allow_javascript=True)

st.markdown("""
<style>
    /* Premium Typography */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif !important;
    }
    
    /* Clean up Streamlit UI */
    #MainMenu {visibility: hidden;}
    header {visibility: hidden;}
    footer {visibility: hidden;}
    
    /* High-End Brutalist/Minimalist Form Styling */
    .stButton>button {
        background-color: #111111;
        color: #FFFFFF;
        border: 1px solid #222222;
        border-radius: 4px;
        padding: 0.5rem 2rem;
        font-weight: 500;
        transition: all 0.2s ease;
    }
    .stButton>button:hover {
        background-color: #333333;
        border-color: #444444;
        color: #FFFFFF;
    }

    /* WCAG 2.4.7 / 1.4.11: viền focus rõ ràng cho người dùng bàn phím (style tùy chỉnh ở trên làm mất focus mặc định) */
    .stButton>button:focus-visible,
    .stDownloadButton>button:focus-visible {
        outline: 3px solid #1a5fb4 !important;
        outline-offset: 2px !important;
        box-shadow: 0 0 0 2px #FFFFFF !important;
    }

    /* WCAG 1.4.3: chú thích ảnh preview mặc định opacity 0.6 (chỉ ~3.9:1), tăng lên để đạt >= 4.5:1 */
    [data-testid="stCaptionContainer"] {
        opacity: 0.85 !important;
    }

    /* WCAG 1.4.3: phụ đề dùng màu chữ của theme (đủ tương phản cả sáng lẫn tối) thay vì #666 cố định */
    .app-subtitle {
        color: inherit;
        opacity: 0.8;
        font-size: 1.1rem;
        margin-top: -1rem;
        margin-bottom: 2rem;
    }

    /* WCAG 1.4.3: ở theme tối, giá trị trên thanh trượt màu đỏ primary chỉ đạt ~3.9:1, dùng đỏ sáng hơn.
       Theme của app theo cài đặt hệ thống (menu đổi theme đã bị ẩn) nên media query phản ánh đúng theme. */
    @media (prefers-color-scheme: dark) {
        [data-testid="stSliderThumbValue"] p {
            color: #FF8C8C !important;
        }
    }

    /* Typography improvements */
    h1 {
        letter-spacing: -0.03em;
        font-weight: 600;
    }
    h2, h3 {
        letter-spacing: -0.02em;
        font-weight: 500;
    }
</style>
""", unsafe_allow_html=True)

st.title("Auto Watermark Tool")
# lang="en": câu phụ đề là tiếng Anh trong trang tiếng Việt (WCAG 3.1.2)
st.markdown("<p class='app-subtitle' lang='en'>Professional media watermarking powered by FFmpeg engine.</p>", unsafe_allow_html=True)

col1, col2 = st.columns([1, 2])

# Nhãn không dùng emoji: trình đọc màn hình đọc tên emoji ("thước tam giác...") trước nhãn thật.
with col1:
    st.header("Tinh chỉnh thông số")
    scale_ratio = st.slider("Kích thước Logo (tỉ lệ so với logo gốc)", 0.05, 1.0, 0.3, 0.05)

    if "pos_x" not in st.session_state:
        st.session_state.pos_x = 0.5
        st.session_state.pos_y = 0.05
        st.session_state.off_x = 0
        st.session_state.off_y = 0

    def apply_preset():
        choice = st.session_state.preset_choice
        preset = POSITION_PRESETS.get(choice)
        if preset:
            st.session_state.pos_x = preset["x"]
            st.session_state.pos_y = preset["y"]
            st.session_state.off_x = preset["x_off"]
            st.session_state.off_y = preset["y_off"]

    def mark_custom():
        # Khi chỉnh tay, ô "Vị trí định sẵn" phải phản ánh đúng trạng thái (WCAG 4.1.2 / 3.2.2)
        st.session_state.preset_choice = "Tùy chỉnh"

    st.selectbox(
        "Vị trí định sẵn",
        list(POSITION_PRESETS.keys()),
        index=0,
        key="preset_choice",
        on_change=apply_preset,
    )

    x_ratio = st.slider("Vị trí ngang (0 = trái, 1 = phải)", 0.0, 1.0, step=0.01, key="pos_x", on_change=mark_custom)
    x_offset = st.slider("Bù trừ ngang (px)", -1000, 1000, step=5, key="off_x", on_change=mark_custom)
    y_ratio = st.slider("Vị trí dọc (0 = trên, 1 = dưới)", 0.0, 1.0, step=0.01, key="pos_y", on_change=mark_custom)
    y_offset = st.slider("Bù trừ dọc (px)", -1000, 1000, step=5, key="off_y", on_change=mark_custom)

    config = {
        "logo_scale_ratio": scale_ratio,
        "x_ratio": x_ratio,
        "x_offset_px": x_offset,
        "y_ratio": y_ratio,
        "y_offset_px": y_offset,
    }

with col2:
    st.header("Tải file lên")
    logo_upload = st.file_uploader("1. Tải lên Logo (Tùy chọn, PNG)", type=['png'])

    # Hỗ trợ cả ảnh và video
    bg_files = st.file_uploader("2. Chọn hoặc kéo thả Ảnh / Video cần đóng logo",
                                type=['png', 'jpg', 'jpeg', 'webp', 'mp4', 'mov', 'avi'],
                                accept_multiple_files=True)


# ==========================================
# HÀM HỖ TRỢ PHIÊN LÀM VIỆC
# ==========================================

def file_key(file_obj):
    return getattr(file_obj, "file_id", None) or f"{file_obj.name}:{file_obj.size}"


def remove_path(path):
    if path and os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    elif path and os.path.exists(path):
        os.remove(path)


def get_preview_source(file_obj):
    """
    Bản sao trên đĩa của file đầu tiên, dùng lại giữa các lần rerun (chỉ copy 1 lần cho mỗi file),
    thay vì copy lại toàn bộ file (có thể tới 1.5GB) mỗi lần kéo thanh trượt.
    """
    key = file_key(file_obj)
    cached = st.session_state.get("preview_src")
    if cached and cached["key"] == key and os.path.exists(cached["path"]):
        return cached["path"]
    if cached:
        remove_path(cached["path"])
    suffix = Path(file_obj.name).suffix or ".bin"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file_obj, tmp)
    file_obj.seek(0)
    st.session_state.preview_src = {"key": key, "path": tmp.name, "duration": None}
    return tmp.name


def clear_result():
    result = st.session_state.pop("result", None)
    if result:
        remove_path(result["dir"])


def short_error(err):
    """Dòng cuối của log FFmpeg thường là nguyên nhân chính."""
    lines = [l for l in str(err).splitlines() if l.strip()]
    return lines[-1] if lines else "Lỗi không xác định"


if not bg_files:
    # Người dùng đã gỡ hết file: dọn file tạm của phiên
    clear_result()
    cached = st.session_state.pop("preview_src", None)
    if cached:
        remove_path(cached["path"])
    st.stop()

# --- QUẢN LÝ LOGO ---
temp_logo_path = None
try:
    if logo_upload is not None:
        # Lưu logo tạm để FFmpeg đọc
        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
            tmp.write(logo_upload.getvalue())
            temp_logo_path = tmp.name
    elif os.path.exists(DEFAULT_LOGO_PATH):
        temp_logo_path = DEFAULT_LOGO_PATH
    else:
        st.error("Không tìm thấy logo mặc định. Hãy tải lên một logo PNG.")
        st.stop()

    st.markdown("---")
    st.subheader("Preview & Thực thi")

    # --- PREVIEW (Ảnh/Video đầu tiên) ---
    first_file = bg_files[0]
    is_video = is_video_name(first_file.name, getattr(first_file, "type", ""))
    preview_path = get_preview_source(first_file)

    if is_video:
        # Giới hạn thanh trượt theo độ dài thật của video
        src = st.session_state.preview_src
        if src["duration"] is None:
            src["duration"] = get_video_duration(preview_path) or 0
        duration = src["duration"]
        max_ts = max(int(duration) - 1, 0) if duration else 60

        preview_ts = st.slider(f"Xem trước tại giây thứ (0–{max_ts})", 0, max_ts, 0)
        if st.button("Cập nhật Preview Video"):
            with st.spinner("Đang trích xuất frame..."):
                try:
                    frame_bytes = extract_frame_fast_seek(preview_path, preview_ts, temp_logo_path, config)
                    st.image(
                        frame_bytes,
                        caption=f"Preview tại {preview_ts}s",
                        alt=f"Khung hình giây thứ {preview_ts} của video {first_file.name} sau khi đóng logo",
                    )
                except FFmpegError as e:
                    # WCAG 3.3.1: báo lỗi bằng chữ thay vì để ứng dụng crash
                    st.error(f"Không tạo được preview: {short_error(e)}")
    else:
        with st.spinner("Đang tạo preview..."):
            try:
                preview_bytes = preview_image_pipe(preview_path, temp_logo_path, config)
                st.image(
                    preview_bytes,
                    caption="Ảnh Preview (Ảnh đầu tiên)",
                    alt=f"Ảnh {first_file.name} sau khi đóng logo theo vị trí và kích thước đang chọn",
                )
            except FFmpegError as e:
                st.error(f"Không tạo được preview cho {first_file.name}: {short_error(e)}")

    # --- XỬ LÝ BATCH ---
    # Kết quả gắn với đúng bộ file + thông số đã dùng; đổi file/thông số thì kết quả cũ bị bỏ.
    batch_signature = (tuple(file_key(f) for f in bg_files), file_key(logo_upload) if logo_upload else None,
                       tuple(sorted(config.items())))
    result = st.session_state.get("result")
    if result and result["signature"] != batch_signature:
        clear_result()
        result = None

    if st.button("Bắt đầu xử lý toàn bộ", type="primary"):
        clear_result()
        total_files = len(bg_files)
        progress_bar = st.progress(0, text=f"Đang xử lý: 0/{total_files} file")

        # Thư mục kết quả tồn tại qua các lần rerun (bấm tải về không làm mất file ZIP)
        out_dir = tempfile.mkdtemp(prefix="watermark_")
        zip_path = os.path.join(out_dir, "watermarked_media.zip")
        seen_names = {}
        failures = []

        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zip_f:
            for idx, f in enumerate(bg_files):
                f_is_video = is_video_name(f.name, getattr(f, "type", ""))
                ext = Path(f.name).suffix.lower() or (".mp4" if f_is_video else ".png")
                out_ext = ".mp4" if f_is_video else ext

                # Tên file tạm theo index, tránh lỗi ký tự đặc biệt
                in_path = os.path.join(out_dir, f"in_{idx}{ext}")
                out_path = os.path.join(out_dir, f"out_{idx}{out_ext}")

                try:
                    f.seek(0)
                    with open(in_path, "wb") as in_f:
                        shutil.copyfileobj(f, in_f)

                    if f_is_video:
                        process_video_to_file(in_path, out_path, temp_logo_path, config)
                    else:
                        process_image_to_file(in_path, out_path, temp_logo_path, config)

                    zip_f.write(out_path, arcname=archive_name_for(f.name, f_is_video, seen_names))
                except (FFmpegError, OSError) as e:
                    failures.append((f.name, str(e)))
                finally:
                    # Dọn file tạm ngay để dung lượng đĩa không tăng theo cả batch
                    remove_path(in_path)
                    remove_path(out_path)

                progress_bar.progress((idx + 1) / total_files,
                                      text=f"Đã xử lý: {f.name} ({idx + 1}/{total_files})")

        st.session_state.result = {
            "signature": batch_signature,
            "dir": out_dir,
            "zip": zip_path,
            "total": total_files,
            "failures": failures,
        }
        result = st.session_state.result

    # --- KẾT QUẢ (hiển thị lại sau mỗi rerun, kể cả sau khi bấm tải về) ---
    if result:
        ok_count = result["total"] - len(result["failures"])
        if result["failures"]:
            st.warning(f"Xử lý xong {ok_count}/{result['total']} file. {len(result['failures'])} file bị lỗi:")
            for name, err in result["failures"]:
                st.markdown(f"- **{name}**: {short_error(err)}")
            with st.expander("Chi tiết lỗi FFmpeg"):
                for name, err in result["failures"]:
                    st.code(f"{name}\n{err}", language=None)
        else:
            st.success(f"Hoàn thành: đã xử lý {ok_count} file. Bấm nút bên dưới để tải về.")

        if ok_count:
            zip_file_path = result["zip"]

            def read_zip():
                # Chỉ đọc file khi người dùng bấm tải (deferred), không giữ ZIP trong RAM ở mỗi lần rerun
                with open(zip_file_path, "rb") as zf:
                    return zf.read()

            st.download_button(
                label="Tải về File ZIP",
                data=read_zip,
                file_name="watermarked_media.zip",
                mime="application/zip",
                on_click="ignore",
            )

finally:
    # Dọn dẹp logo tạm nếu có
    if logo_upload is not None and temp_logo_path and os.path.exists(temp_logo_path):
        os.remove(temp_logo_path)

