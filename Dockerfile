FROM python:3.11-slim

# Cài đặt ffmpeg (bao gồm ffprobe)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Chạy bằng user thường (uid 1000), như Hugging Face Spaces yêu cầu.
# HOME phải ghi được vì Streamlit lưu dữ liệu tạm trong ~/.streamlit.
RUN useradd -m -u 1000 user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1

# Thiết lập thư mục làm việc bên trong container
WORKDIR /app

# Copy file requirements vào trước để tận dụng bộ nhớ đệm (cache) của Docker
COPY --chown=user requirements.txt .

# Cài đặt các thư viện Python (Streamlit)
RUN pip install --no-cache-dir -r requirements.txt

# Cấu hình Streamlit (giới hạn upload 1.5GB, ...)
COPY --chown=user .streamlit/config.toml .streamlit/config.toml

# Copy code và logo vào trong container
COPY --chown=user watermark.py logo_editor.py test.py logo-01.png ./

USER user

# Mở port 8501 để Streamlit giao tiếp với bên ngoài
EXPOSE 8501

# Lệnh khởi chạy tool khi container được bật lên
CMD ["streamlit", "run", "test.py", "--server.port=8501", "--server.address=0.0.0.0"]
