"""Production WSGI entrypoint.  Serve with:  gunicorn wsgi:app

The Flask application lives in app/server.py and wires src/ onto sys.path at
import time. This shim puts app/ on the path so `server` imports cleanly no
matter what the working directory is, then re-exports its `app` object as the
WSGI callable gunicorn binds to.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app"))

from server import app  # noqa: E402  -- app/server.py exposes the Flask app as `app`

__all__ = ["app"]
