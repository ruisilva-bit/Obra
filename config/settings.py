import os
from ipaddress import IPv4Network
from pathlib import Path
from urllib.parse import urlsplit

from .networks import parse_client_nets

BASE_DIR = Path(__file__).resolve().parent.parent
MODE = os.environ.get("OBRA_SETTINGS", "development")
if MODE not in {"development", "production", "test"}:
    raise ValueError("OBRA_SETTINGS inválido")
DEBUG = MODE == "development"
if MODE == "production":
    SECRET_KEY = os.environ["OBRA_SECRET_KEY"]
    ORIGIN = os.environ["OBRA_ORIGIN"]
    DB_PATH = Path(os.environ["OBRA_DB_PATH"])
    MAINTENANCE_FILE = Path(
        os.environ.get("OBRA_MAINTENANCE_FILE", "/etc/obra/maintenance")
    )
else:
    SECRET_KEY = "django-insecure-local-development-only"
    ORIGIN = "http://testserver" if MODE == "test" else "http://127.0.0.1:8080"
    dev_dir = Path(os.environ.get("OBRA_DEV_DIR", BASE_DIR / ".obra-dev"))
    dev_dir.mkdir(parents=True, exist_ok=True)
    DB_PATH = dev_dir / "obra.sqlite3"
    MAINTENANCE_FILE = dev_dir / "maintenance"
origin = urlsplit(ORIGIN)
if (
    not origin.hostname
    or origin.scheme != "http"
    or origin.netloc != ORIGIN.removeprefix("http://")
    or origin.username
    or "*" in origin.hostname
    or origin.hostname.startswith(".")
):
    raise ValueError("OBRA_ORIGIN deve ser uma origem HTTP explícita")
# 127.0.0.1 só é aceite no Host para o healthcheck local (ver config.middleware).
ALLOWED_HOSTS = list(dict.fromkeys([origin.hostname, "127.0.0.1"]))
HEALTHCHECK_PATH = "/healthz"
HEALTHCHECK_HOSTS = frozenset({"127.0.0.1", f"127.0.0.1:{origin.port or 80}"})
if MODE == "production" and origin.hostname != "127.0.0.1":
    CLIENT_NETS = parse_client_nets(os.environ["OBRA_CLIENT_NET"])
else:
    CLIENT_NETS = (IPv4Network("127.0.0.0/8"),)
ROOT_URLCONF = "config.urls"
INSTALLED_APPS = ["django.contrib.staticfiles", "contractors"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.trust_boundary",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DB_PATH,
        "OPTIONS": {"timeout": 5, "transaction_mode": "IMMEDIATE"},
    }
}
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": ["django.template.context_processors.request"]
        },
    }
]
LANGUAGE_CODE = "pt-pt"
TIME_ZONE = "Europe/Lisbon"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = Path(
    os.environ.get(
        "OBRA_STATIC_ROOT",
        BASE_DIR / "staticfiles"
        if MODE == "production"
        else DB_PATH.parent / "staticfiles",
    )
)
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if MODE == "production"
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}
if MODE != "production":
    STATIC_ROOT.mkdir(parents=True, exist_ok=True)
    WHITENOISE_USE_FINDERS = True
CSRF_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024
