#!/bin/sh
# Container entrypoint: runs before the app's command (the Dockerfile CMD).
#
# Railway mounts the analytics volume at start time, owned by root, so the
# non-root app user can't write to it. This script starts as root just long
# enough to hand that folder to appuser, then drops to appuser for good.
set -e  # Stop at the first command that fails.

# Only root can change who owns a folder. If the container was started as
# another user (for example `docker run --user`), go straight to the app.
if [ "$(id -u)" = "0" ]; then
    # ANALYTICS_DIR points at the volume on Railway (backend/analytics/analytics.py).
    # -R also fixes files root wrote earlier, so appuser can append to them.
    if [ -n "$ANALYTICS_DIR" ] && [ -d "$ANALYTICS_DIR" ]; then
        chown -R appuser:appuser "$ANALYTICS_DIR"
    fi
    # setpriv (util-linux, already in the base image) switches user and group
    # to appuser with no way back to root. exec replaces this shell, so the
    # app gets Railway's stop signal directly.
    exec setpriv --reuid=appuser --regid=appuser --init-groups "$@"
fi

exec "$@"
