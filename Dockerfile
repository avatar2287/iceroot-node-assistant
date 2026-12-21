FROM python:3.12-slim
RUN useradd -r -u 10001 -m assistant && mkdir /data && chown assistant:assistant /data
WORKDIR /app
COPY bot.py /app/bot.py
USER assistant
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STATE_DIR=/data
CMD ["python", "/app/bot.py"]
