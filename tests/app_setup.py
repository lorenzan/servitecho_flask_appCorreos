"""Shared test app bound to a throwaway SQLite file (instance/tecuns.db is never touched).

Import this module before anything from the project so the database URI is
patched before app.py builds the application.
"""

import atexit
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

_db_fd, DB_PATH = tempfile.mkstemp(suffix=".db")
os.close(_db_fd)

import config  # noqa: E402

config.Config.SQLALCHEMY_DATABASE_URI = "sqlite:///" + DB_PATH.replace("\\", "/")
config.Config.WTF_CSRF_ENABLED = False

from app import app  # noqa: E402
from extensions import db  # noqa: E402

app.config["TESTING"] = True


@atexit.register
def _cleanup():
    with app.app_context():
        db.session.remove()
        db.engine.dispose()
    try:
        os.remove(DB_PATH)
    except OSError:
        pass
