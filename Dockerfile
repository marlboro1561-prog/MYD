FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py ./
COPY games ./games
COPY public ./public

EXPOSE 8080

# 방 상태가 프로세스 메모리에 있으므로 반드시 워커 1개(-w 1) + 스레드 8개.
# SSE 연결이 오래 유지되므로 --timeout 0 (워커 타임아웃 없음).
CMD exec gunicorn -w 1 --threads 8 --timeout 0 -b 0.0.0.0:${PORT} app:app
