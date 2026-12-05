#!/bin/sh
# Container entrypoint: runs before the app's command (the Dockerfile CMD).
#
# Railway mounts the analytics volume at start time, owned by root, so the
# non-root app user can't write to it. This script starts as root just long
# enough to hand that folder to appuser, then drops to appuser for good.
#
# A Railway "Custom Start Command" replaces this entrypoint, so the app would
# run as root: leave that setting empty (the app logs a warning if it starts
# as root).
set -e  # Stop at the first command that fails.

# Only root can change who owns a folder. If the container was started as
# another user (for example `docker run --user`), go straight to the app.
if [ "$(id -u)" = "0" ]; then
    # ANALYTICS_DIR points at the volume on Railway (backend/analytics/analytics.py).
    # -R also fixes files root wrote earlier, so appuser can append to them.
    # With -R, chown changes a symbolic link itself, never the file it points
    # to, so a link planted in the volume can't hand appuser a system file.
    if [ -n "$ANALYTICS_DIR" ] && [ -d "$ANALYTICS_DIR" ]; then
        # A failed chown must not keep the site down: pages and answers still
        # work, and only the analytics writes fail (the app logs each one).
        chown -R appuser:appuser "$ANALYTICS_DIR" \
            || echo "docker-entrypoint: could not chown $ANALYTICS_DIR; analytics writes may fail" >&2
    fi
    # setpriv keeps the environment, so HOME would still be /root, which
    # appuser can't write. Point it at appuser's own home folder.
    export HOME=/home/appuser
    # setpriv (util-linux, already in the base image) switches user and group
    # to appuser with no way back to root. --no-new-privs also stops the
    # setuid programs in the image (su, mount, passwd...) from ever granting
    # root again. exec replaces this shell, so the app gets Railway's stop
    # signal directly.
    exec setpriv --reuid=appuser --regid=appuser --init-groups --no-new-privs "$@"
fi

exec "$@"
