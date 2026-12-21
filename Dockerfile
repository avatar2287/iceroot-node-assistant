FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 bot
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .
RUN mkdir -p /data && chown bot:bot /data
USER bot
VOLUME ["/data"]
CMD ["python", "-m", "iceroot_assistant"]

