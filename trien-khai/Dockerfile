# Bản web của T - Trading. Cách chạy nằm trong docs/trien-khai.md.
FROM python:3.12-slim-trixie

# OPENBLAS_NUM_THREADS: mỗi luồng của numpy giữ sẵn hàng chục MB, mà ở đây không có phép tính nào cần nhiều luồng
# SQLITE_TMPDIR: dọn kho giá cần một file tạm to bằng cả kho, để ở ổ đĩa chứ không để trong bộ nhớ
ENV PYTHONUTF8=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    OPENBLAS_NUM_THREADS=1 MALLOC_ARENA_MAX=2 \
    SO_GIAO_DICH_DATA=/du-lieu SO_GIAO_DICH_SAO_LUU=/sao-luu SO_GIAO_DICH_DIA_CHI=0.0.0.0:8000 \
    SQLITE_TMPDIR=/sao-luu/dang-chep

WORKDIR /app
COPY requirements.txt requirements-may-chu.txt ./
RUN pip install --no-cache-dir --only-binary :all: -r requirements-may-chu.txt
COPY server ./server

# Mã nguồn thuộc về root nên phần mềm chạy bằng tài khoản so chỉ đọc được, và chỉ ghi được vào hai thư mục dữ liệu
RUN python -m compileall -q server \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin so \
    && install -d -o so -g so -m 700 /du-lieu /sao-luu
USER so

EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s --retries=3 \
    CMD ["python", "-I", "-S", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=8)"]
CMD ["python", "server/app.py", "--server"]
