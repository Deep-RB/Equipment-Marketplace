"""MAKRON settings.

Values that differ between machines (secret key, debug, hosts, database) come from the
environment or a `.env` file next to manage.py. See `.env.example`.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def env_str(name, default=""):
    """The value, or the default when it is missing or left blank (as in a copied .env.example)."""
    value = os.environ.get(name, "").strip()
    return value or default


def env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
DEBUG = env_bool("DEBUG", False)
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and fill it in.")
    SECRET_KEY = "dev-only-insecure-key-change-me"

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "127.0.0.1,localhost" if DEBUG else "")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.contrib.sitemaps",
    "apps.core",
    "apps.accounts",
    "apps.catalog",
    "apps.content",
    "apps.companies",
    "apps.machines",
    "apps.rentals",
    "apps.partnerships",
    "apps.finance",
    "apps.analytics",
    "apps.notifications",
    "apps.trust",
    "apps.assistant",
    "apps.panel",
    "apps.workspace",
]

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "workspace:home"
LOGOUT_REDIRECT_URL = "core:home"
PASSWORD_RESET_TIMEOUT = 60 * 60 * 24  # reset links work for one day

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.site",
                "apps.notifications.context_processors.unread",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# SQLite by default. Set DB_ENGINE=postgresql or mysql (plus DB_NAME, DB_USER, ...) in production.
DB_ENGINE = env_str("DB_ENGINE", "sqlite3")
if DB_ENGINE == "sqlite3":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / env_str("DB_NAME", "db.sqlite3"),
            # Several web workers at once: wait for a lock instead of failing, take the write lock
            # at the start of a transaction, and let readers carry on while one worker writes (WAL).
            "OPTIONS": {
                "timeout": 20,
                "transaction_mode": "IMMEDIATE",
                "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
            },
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": f"django.db.backends.{DB_ENGINE}",
            "NAME": env_str("DB_NAME", "makron"),
            "USER": os.environ.get("DB_USER", ""),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": env_str("DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("DB_PORT", ""),
            "CONN_MAX_AGE": env_int("DB_CONN_MAX_AGE", 60),
            "CONN_HEALTH_CHECKS": True,
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

if TESTING:
    # Fast hashing in the test suite only.
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
TEST_RUNNER = "apps.core.testing.Runner"   # each test also starts with an empty cache

# Cache: login limits and rate limits live here, so every web worker must share it.
# locmem (one process; development), db (a table in the database: run `manage.py createcachetable`),
# file (a folder on this server) or redis (CACHE_LOCATION=redis://127.0.0.1:6379/1, needs the redis package).
CACHE_BACKEND = env_str("CACHE_BACKEND", "locmem" if DEBUG or TESTING else "db")
CACHE_LOCATION = env_str("CACHE_LOCATION", "")
_CACHE_CLASSES = {
    "locmem": ("django.core.cache.backends.locmem.LocMemCache", "makron"),
    "db": ("django.core.cache.backends.db.DatabaseCache", "makron_cache"),
    "file": ("django.core.cache.backends.filebased.FileBasedCache", str(BASE_DIR / "cache")),
    "redis": ("django.core.cache.backends.redis.RedisCache", "redis://127.0.0.1:6379/1"),
}
if TESTING:
    CACHE_BACKEND = "locmem"
if CACHE_BACKEND not in _CACHE_CLASSES:
    raise RuntimeError(f"CACHE_BACKEND must be one of {', '.join(_CACHE_CLASSES)}.")
CACHES = {"default": {"BACKEND": _CACHE_CLASSES[CACHE_BACKEND][0],
                      "LOCATION": CACHE_LOCATION or _CACHE_CLASSES[CACHE_BACKEND][1]}}

# Behind a reverse proxy (nginx, a load balancer) REMOTE_ADDR is the proxy. Set this to the number
# of proxies in front of Django so the visitor's address is read from X-Forwarded-For instead.
TRUSTED_PROXIES = env_int("TRUSTED_PROXIES", 0)

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Languages: English is the key language; Bangla comes from locale/bn.txt (manage.py build_bn).
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("bn", "বাংলা")]
LOCALE_PATHS = [BASE_DIR / "locale"]
LANGUAGE_COOKIE_NAME = "makron_lang"
LANGUAGE_COOKIE_AGE = 60 * 60 * 24 * 365
USE_I18N = True

TIME_ZONE = "Asia/Dhaka"
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = Path(env_str("STATIC_ROOT", BASE_DIR / "staticfiles"))
# In production (`manage.py collectstatic`) every file gets a name with its content hash and a
# compressed copy, and WhiteNoise serves them with a one-year cache: a new version is a new name.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG or TESTING
                    else "apps.core.storage.StaticStorage"},
}
MEDIA_URL = "media/"
MEDIA_ROOT = Path(env_str("MEDIA_ROOT", BASE_DIR / "media"))
# Uploaded machine photos are public. nginx (or another web server) should serve MEDIA_ROOT at /media/;
# on a host without one, SERVE_MEDIA=1 lets Django serve them.
SERVE_MEDIA = env_bool("SERVE_MEDIA", False)
# Verification documents: never served as static files, only through a view that checks who asks.
PRIVATE_MEDIA_ROOT = Path(env_str("PRIVATE_MEDIA_ROOT", BASE_DIR / "private"))

# Production hardening (switched on by HTTPS_ONLY=1 behind a TLS-terminating server).
HTTPS_ONLY = env_bool("HTTPS_ONLY", False)
if HTTPS_ONLY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    LANGUAGE_COOKIE_SECURE = True
    # Browsers remember to use HTTPS only. Start with the default (30 days); raise it to a year
    # once the site is stable, and add subdomains / preload only if every subdomain has HTTPS.
    SECURE_HSTS_SECONDS = env_int("HSTS_SECONDS", 60 * 60 * 24 * 30)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("HSTS_INCLUDE_SUBDOMAINS", False)
    SECURE_HSTS_PRELOAD = env_bool("HSTS_PRELOAD", False)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
CSRF_COOKIE_HTTPONLY = True        # the assistant reads the token from its form, never from the cookie
LANGUAGE_COOKIE_SAMESITE = "Lax"
CSRF_FAILURE_VIEW = "apps.core.views.csrf_failure"

# Content-Security-Policy (apps/core/middleware.py): scripts only from this site and the pinned
# cdnjs libraries (apps/core/vendor.py), no inline scripts, no plugins, no framing.
CDN_ORIGIN = "https://cdnjs.cloudflare.com"
CONTENT_SECURITY_POLICY = {
    "default-src": ["'self'"],
    "script-src": ["'self'", CDN_ORIGIN],
    "style-src": ["'self'", "'unsafe-inline'", CDN_ORIGIN],   # the libraries set inline styles
    "img-src": ["'self'", "data:", "blob:"],
    "font-src": ["'self'", "data:", CDN_ORIGIN],
    "media-src": ["'self'"],
    "connect-src": ["'self'"],
    "manifest-src": ["'self'"],
    "worker-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
}
# CSP_REPORT_ONLY=1 sends the policy as Content-Security-Policy-Report-Only: browsers only report.
CSP_REPORT_ONLY = env_bool("CSP_REPORT_ONLY", False)
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"

# Shown in the footer, contact page and page titles.
SITE_NAME = "MAKRON"
SITE_TAGLINE = "Shared Power. Greater Possibilities."
CONTACT_EMAIL = env_str("CONTACT_EMAIL", "support@makron.demo")

# Email: printed to the server console in development unless an SMTP host is set.
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_BACKEND = env_str(
    "EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend" if EMAIL_HOST or not DEBUG
    else "django.core.mail.backends.console.EmailBackend",
)
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", f"MAKRON <{CONTACT_EMAIL}>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL
# Who gets an email with the details when a page fails with a server error: "Name <email>, ...".
ADMINS = [(addr.split("<")[0].strip() or addr, addr.split("<")[-1].rstrip(">").strip())
          for addr in env_list("ADMINS")]

# SMS for phone verification: "" = off, "console" = write to the server log (development).
SMS_BACKEND = os.environ.get("SMS_BACKEND", "console" if DEBUG else "")

# One-tap demo accounts on the login page (manage.py seed_demo creates them). Never on a real site.
DEMO_MODE = env_bool("DEMO_MODE", False)
# Django's built-in admin (/django-admin/) is off: administrators use the MAKRON panel at /admin/.
# A developer can switch it on for an emergency fix with DJANGO_ADMIN=1.
DJANGO_ADMIN = env_bool("DJANGO_ADMIN", False)

# Logs go to the console (gunicorn / systemd keep them); LOG_FILE adds a rotating file as well.
# Server errors are also emailed to ADMINS when email is set up.
LOG_FILE = str(BASE_DIR / env_str("LOG_FILE")) if env_str("LOG_FILE") else ""   # relative to the project
LOG_LEVEL = env_str("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "filters": {"production": {"()": "django.utils.log.RequireDebugFalse"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
        "null": {"class": "logging.NullHandler"},
        "mail_admins": {"class": "django.utils.log.AdminEmailHandler", "level": "ERROR",
                        "filters": ["production"]},
        **({"file": {"class": "logging.handlers.RotatingFileHandler", "filename": LOG_FILE, "formatter": "plain",
                     "maxBytes": 5 * 1024 * 1024, "backupCount": 5, "encoding": "utf-8"}} if LOG_FILE else {}),
    },
    "root": {"handlers": ["console", *(["file"] if LOG_FILE else [])], "level": "WARNING"},
    "loggers": {
        "django.request": {"handlers": ["mail_admins"], "level": "ERROR"},
        # Bots asking for the server's IP or another name: refused with 400, nothing to fix.
        "django.security.DisallowedHost": {"handlers": ["null"], "propagate": False},
        "makron": {"level": LOG_LEVEL},
        "apps": {"level": LOG_LEVEL},
    },
}

# Backups (manage.py backup): where the archives go and how many to keep.
BACKUP_DIR = Path(env_str("BACKUP_DIR", BASE_DIR / "backups"))
BACKUP_KEEP = env_int("BACKUP_KEEP", 14)
