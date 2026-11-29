FROM python:3.11-slim

# Thiết lập thư mục làm việc bên trong container
WORKDIR /app

# Cài đặt ffmpeg (bao gồm ffprobe)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Copy file requirements vào trước để tận dụng bộ nhớ đệm (cache) của Docker
COPY requirements.txt .

# Cài đặt các thư viện Python (Streamlit)
RUN pip install --no-cache-dir -r requirements.txt

# Cấu hình Streamlit (giới hạn upload 1.5GB, ...) - trước đây thiếu nên Docker chỉ cho upload 200MB
COPY .streamlit/config.toml .streamlit/config.toml

# Copy code và logo vào trong container
COPY watermark.py test.py logo-01.png ./

# Mở port 8501 để Streamlit giao tiếp với bên ngoài
EXPOSE 8501

# Lệnh khởi chạy tool khi container được bật lên
CMD ["streamlit", "run", "test.py", "--server.port=8501", "--server.address=0.0.0.0"]
