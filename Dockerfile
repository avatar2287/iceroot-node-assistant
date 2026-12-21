FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -r -u 10001 -m assistant \
    && mkdir /data && chown assistant:assistant /data
WORKDIR /app
COPY bot.py /app/bot.py
USER assistant
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STATE_DIR=/data
CMD ["python", "/app/bot.py"]
