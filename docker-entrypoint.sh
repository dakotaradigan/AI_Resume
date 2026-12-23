#!/bin/sh
# Container entrypoint: runs before the app's command (the Dockerfile CMD).
#
# It starts as root and drops to appuser for good. It does what `USER appuser`
# in the Dockerfile would do, and it also blocks setuid programs (see below).
#
# A Railway "Custom Start Command" replaces this entrypoint, so the app would
# run as root: leave that setting empty (the app logs a warning if it starts
# as root).
set -e  # Stop at the first command that fails.

# Only root can switch users. If the container was started as another user
# (for example `docker run --user`), go straight to the app.
if [ "$(id -u)" = "0" ]; then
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
