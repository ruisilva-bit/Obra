import os
from tempfile import TemporaryDirectory

_test_dir = TemporaryDirectory(prefix="obra-tests-")
os.environ["OBRA_SETTINGS"] = "test"
os.environ["OBRA_DEV_DIR"] = _test_dir.name

from .settings import *  # noqa: E402,F403

DATABASES["default"]["TEST"] = {"NAME": DB_PATH.parent / "test.sqlite3"}  # noqa: F405
