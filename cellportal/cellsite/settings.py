"""Minimal Django project for the cellportal app outside salmobase: development, `salmo-cells serve`, and the public
demo (deploy scripts set the variables below). The portal has no database: it reads a data root (celldata publish)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if h != "*"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
INSTALLED_APPS = ["django.contrib.staticfiles", "cellportal"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "django.middleware.common.CommonMiddleware",
              "django.middleware.csrf.CsrfViewMiddleware",  # the editor posts
              "django.middleware.clickjacking.XFrameOptionsMiddleware"]
# Beside salmobase's own site on the same host (docs/SALMOBASE.md): a cookie of our own name and path, so neither site
# reads or replaces the other's (only the editor's form sets one); our pages framed by the same site only; and
# browsers told not to guess content types (SecurityMiddleware).
CSRF_COOKIE_NAME = "cellportal_csrftoken"
CSRF_COOKIE_PATH = "/cells/"
X_FRAME_OPTIONS = "SAMEORIGIN"
ROOT_URLCONF = "cellsite.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [Path(__file__).resolve().parent / "templates"],
    "APP_DIRS": True,
}]
DATABASES = {}
STATIC_URL = os.environ.get("DJANGO_STATIC_URL", "/cells/static/")
STATIC_ROOT = os.environ.get("DJANGO_STATIC_ROOT")  # collectstatic's target on a server
# The container serves its static files itself (cellsite/urls.py): behind salmobase's Apache, which can't see them
CELLPORTAL_SERVE_STATIC = os.environ.get("CELLPORTAL_SERVE_STATIC") == "1"

# The data root (celldata publish): catalog.json, genes/<version>/, datasets/<id>/<version>/. The server reads its
# tables from this folder; the browser fetches the datasets' files from CELLPORTAL_DATA_URL. Locally (the default)
# the portal serves the folder itself at /cells/data/; on salmobase, Apache serves it and the portal only reads it.
CELLPORTAL_DATA_ROOT = os.environ.get("CELLPORTAL_DATA_ROOT", str(BASE_DIR.parent / "data" / "published"))
CELLPORTAL_SERVE_DATA = os.environ.get("CELLPORTAL_SERVE_DATA", "1") == "1"
CELLPORTAL_DATA_URL = os.environ.get("CELLPORTAL_DATA_URL", "/cells/data/")
# DuckDB's limits per query, for a small server shared with other sites (e.g. "256MB" and 2); unset: DuckDB's defaults
CELLPORTAL_DUCKDB_MEMORY = os.environ.get("CELLPORTAL_DUCKDB_MEMORY", "")
CELLPORTAL_DUCKDB_THREADS = int(os.environ.get("CELLPORTAL_DUCKDB_THREADS", "0"))
# The atlas editor (local install only): the atlas sources it writes, celldata/atlas in a clone. Unset, the editor is
# off and the site read-only (salmobase and the demo). `salmo-cells serve --edit` sets it.
CELLPORTAL_ATLAS_DIR = os.environ.get("CELLPORTAL_ATLAS_DIR", "")

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
LOGGING = {
    "version": 1,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"cellportal": {"handlers": ["console"], "level": "INFO"}},
}
