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
# exec makes uvicorn replace the shell, so it receives the stop signal itself.
# On that signal it stops taking new requests and lets answers in progress
# finish for up to 10 seconds, then cancels them and runs the app's shutdown
# (which sends the queued trace spans, up to 2 seconds). Railway waits 15
# seconds before a hard kill (drainingSeconds in railway.json), so both fit.
# Without the limit uvicorn waits for every answer, and a long one meets the
# hard kill, which skips the shutdown and loses its spans. With nothing in
# flight, the app exits in under a second either way.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --timeout-graceful-shutdown 10"]
