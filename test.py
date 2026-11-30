import streamlit as st
import importlib
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

import watermark

# Streamlit Cloud chạy lại test.py sau mỗi lần deploy nhưng giữ module watermark cũ trong bộ nhớ,
# khiến code mới gọi hàm với chữ ký cũ (TypeError). Nạp lại module mỗi lần chạy để luôn dùng bản mới.
importlib.reload(watermark)

from watermark import (  # noqa: E402
    FFmpegError,
    archive_name_for,
    editor_background_jpeg,
    editor_logo_png,
    frame_size,
    get_video_duration,
    is_video_name,
    logo_info,
    process_image_to_file,
    process_video_to_file,
)
from logo_editor import default_box, logo_editor  # noqa: E402

# --- ĐƯỜNG DẪN LOGO MẶC ĐỊNH ---
DEFAULT_LOGO_PATH = str(Path(__file__).resolve().parent / "logo-01.png")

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
st.markdown("<p class='app-subtitle' lang='en'>Professional media watermarking powered by FFmpeg engine.</p>",
            unsafe_allow_html=True)

col1, col2 = st.columns([1, 2])

# Nhãn không dùng emoji: trình đọc màn hình đọc tên emoji ("thước tam giác...") trước nhãn thật.
with col1:
    st.header("1. Logo")
    default_available = os.path.exists(DEFAULT_LOGO_PATH)
    use_default_logo = st.checkbox("Dùng logo mặc định", value=default_available,
                                   disabled=not default_available, key="use_default_logo")
    extra_logos = st.file_uploader(
        "Thêm logo khác (PNG, có thể chọn nhiều file)",
        type=["png"], accept_multiple_files=True, key="extra_logos",
        help="Các logo được đóng cùng lúc lên mỗi ảnh/video. Kéo thả từng logo trên ảnh mẫu bên dưới.",
    )

    # Danh sách logo theo thứ tự: logo mặc định (nếu bật) rồi tới các logo tải lên.
    # Mỗi phần tử: (id ổn định, tên hiển thị, nguồn ảnh: đường dẫn hoặc file upload)
    logo_entries = []
    if use_default_logo and default_available:
        logo_entries.append(("logo_default", "Logo mặc định", DEFAULT_LOGO_PATH))
    for up in extra_logos or []:
        logo_entries.append((f"logo_{getattr(up, 'file_id', up.name)}", up.name, up))

    if not logo_entries:
        st.warning("Chưa có logo nào. Bật logo mặc định hoặc tải lên ít nhất một logo PNG.")
    else:
        st.caption(f"Đang dùng {len(logo_entries)} logo. Logo thêm sau nằm trên cùng.")

with col2:
    st.header("2. Ảnh / Video")
    bg_files = st.file_uploader("Chọn hoặc kéo thả Ảnh / Video cần đóng logo",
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
    st.session_state.preview_src = {"key": key, "path": tmp.name, "duration": None, "size": None}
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

if not logo_entries:
    # Cảnh báo "chưa có logo" đã hiện ở cột Logo
    st.stop()

# --- QUẢN LÝ LOGO ---
# Logo tải lên được ghi ra file tạm để FFmpeg đọc; logo mặc định dùng thẳng đường dẫn.
temp_logo_paths = []
try:
    logo_paths = {}
    for lid, name, source in logo_entries:
        if isinstance(source, str):
            logo_paths[lid] = source
        else:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
                tmp.write(source.getvalue())
            logo_paths[lid] = tmp.name
            temp_logo_paths.append(tmp.name)

    st.markdown("---")
    st.subheader("3. Đặt logo trên ảnh mẫu")

    # Ảnh/video đầu tiên là ảnh mẫu: người dùng kéo-thả logo trên đó, rồi bố cục này được đóng y hệt
    # (co giãn theo kích thước) lên mọi file trong batch.
    first_file = bg_files[0]
    is_video = is_video_name(first_file.name, getattr(first_file, "type", ""))
    preview_path = get_preview_source(first_file)
    src = st.session_state.preview_src
    try:
        if src.get("size") is None:
            src["size"] = frame_size(preview_path)
        reference_size = src["size"]
        infos = {lid: logo_info(path) for lid, path in logo_paths.items()}
    except FFmpegError as e:
        st.error(f"Không đọc được file: {short_error(e)}")
        st.stop()

    preview_ts = 0
    if is_video:
        # Khung hình làm nền cho trình kéo-thả; giới hạn theo độ dài thật của video
        if src["duration"] is None:
            src["duration"] = get_video_duration(preview_path) or 0
        duration = src["duration"]
        max_ts = max(int(duration) - 1, 0) if duration else 60
        preview_ts = st.slider(f"Khung hình làm mẫu: giây thứ (0–{max_ts})", 0, max_ts, 0)

    # Bố cục logo: {id: {"x", "y", "w"}} theo tỉ lệ ảnh mẫu. Logo mới được đặt ở một góc chưa dùng.
    layout = st.session_state.setdefault("logo_layout", {})
    for index, (lid, _, _) in enumerate(logo_entries):
        if lid not in layout:
            lw, lh, _ = infos[lid]
            layout[lid] = default_box(index, lw, lh, *reference_size)
    for lid in list(layout):
        if lid not in logo_paths:
            del layout[lid]

    bg_key = (src["key"], preview_ts)
    if st.session_state.get("editor_bg_key") != bg_key:
        try:
            st.session_state.editor_bg = editor_background_jpeg(preview_path, preview_ts)
            st.session_state.editor_bg_key = bg_key
        except FFmpegError as e:
            st.error(f"Không tạo được ảnh mẫu: {short_error(e)}")
            st.stop()
    png_cache = st.session_state.setdefault("editor_logo_png", {})
    editor_logos = []
    for number, (lid, name, _) in enumerate(logo_entries, start=1):
        if lid not in png_cache:
            png_cache[lid] = editor_logo_png(logo_paths[lid])
        lw, lh, _ = infos[lid]
        editor_logos.append({"id": lid, "label": f"Logo {number}: {name}", "png": png_cache[lid], "aspect": lh / lw})

    st.caption("Kéo logo bằng chuột để di chuyển, kéo chấm tròn xanh để đổi kích thước. "
               "Logo tự hít vào mép và đường giữa của ảnh và của logo khác (đường gióng màu hồng); "
               "giữ Shift để kéo thẳng ngang/dọc, giữ Alt để tắt hít. "
               "Bàn phím: Tab để chọn logo, phím mũi tên để di chuyển (giữ Shift để đi nhanh), + / - để đổi kích thước."
               + (" Bố cục này được áp dụng y hệt cho mọi ảnh/video, tự co giãn theo kích thước từng file."
                  if len(bg_files) > 1 else ""))
    new_layout = logo_editor(
        key=f"logo_editor_{st.session_state.get('editor_version', 0)}",
        background_jpeg=st.session_state.editor_bg,
        background_size=reference_size,
        background_alt=f"Ảnh mẫu: {first_file.name}",
        logos=editor_logos,
        layout=layout,
    )
    if new_layout:
        for lid, box in new_layout.items():
            if lid in layout:
                layout[lid] = {"x": float(box["x"]), "y": float(box["y"]), "w": float(box["w"])}


    def reset_layout():
        st.session_state.logo_layout = {}
        st.session_state.editor_version = st.session_state.get("editor_version", 0) + 1


    st.button("Đặt lại vị trí logo", on_click=reset_layout)

    logos = [{"path": logo_paths[lid], "box": layout[lid]} for lid, _, _ in logo_entries]

    # --- XỬ LÝ BATCH ---
    # Kết quả gắn với đúng bộ file + bố cục đã dùng; đổi file/bố cục thì kết quả cũ bị bỏ.
    batch_signature = (tuple(file_key(f) for f in bg_files), reference_size,
                       tuple((lid, round(b["x"], 5), round(b["y"], 5), round(b["w"], 5))
                             for lid, b in ((lid, layout[lid]) for lid, _, _ in logo_entries)))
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

                # File đầu tiên đã có bản sao trên đĩa (dùng cho ảnh mẫu): dùng lại, không copy lần nữa.
                # Bản sao này thuộc về phần xem trước nên KHÔNG được xoá ở cuối vòng lặp.
                preview = st.session_state.get("preview_src")
                reuse_preview = bool(
                    idx == 0 and preview
                    and preview["key"] == file_key(f)
                    and os.path.exists(preview["path"])
                )

                # Tên file tạm theo index, tránh lỗi ký tự đặc biệt
                in_path = preview["path"] if reuse_preview else os.path.join(out_dir, f"in_{idx}{ext}")
                out_path = os.path.join(out_dir, f"out_{idx}{out_ext}")

                try:
                    if not reuse_preview:
                        f.seek(0)
                        with open(in_path, "wb") as in_f:
                            shutil.copyfileobj(f, in_f)

                    if f_is_video:
                        process_video_to_file(in_path, out_path, logos, reference_size)
                    else:
                        process_image_to_file(in_path, out_path, logos, reference_size)

                    zip_f.write(out_path, arcname=archive_name_for(f.name, f_is_video, seen_names))
                except (FFmpegError, OSError) as e:
                    failures.append((f.name, str(e)))
                finally:
                    # Dọn file tạm ngay để dung lượng đĩa không tăng theo cả batch
                    if not reuse_preview:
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
    # Dọn dẹp các logo tạm
    for path in temp_logo_paths:
        remove_path(path)