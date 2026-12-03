FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Run the app as a non-root user: it binds a high port and only needs to write
# its analytics files, so root buys nothing and widens blast radius.
RUN adduser --disabled-password --gecos "" appuser && chown -R appuser /app

# No `USER appuser` here: the container starts as root so the entrypoint can
# chown the analytics volume (Railway mounts it owned by root at start time),
# then the entrypoint drops to appuser before the app starts. The script sits
# outside /app so it stays root-owned and appuser can't change it.
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 755 /usr/local/bin/docker-entrypoint.sh

WORKDIR /app/backend

ENTRYPOINT ["docker-entrypoint.sh"]
# exec makes uvicorn replace the shell, so it receives the stop signal and
# shuts down cleanly (lifespan cleanup, OTel span flush) instead of being killed.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
