"""Deployment-compatibility entrypoint.

The application lives in the ``app`` package; the canonical uvicorn target is
``app.main:app`` (the Dockerfile's CMD). This shim keeps an old
``uvicorn main:app`` start command serving the site instead of crashing.

Such a command (a Railway Custom Start Command) replaces the image's
entrypoint as well as its CMD: the app then runs as root, without the
graceful-shutdown limit. The app logs a warning at startup when it runs as
root. Keep that Railway setting empty.
"""

from app.main import app

__all__ = ["app"]
