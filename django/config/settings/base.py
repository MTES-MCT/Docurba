from pathlib import Path

import sentry_sdk
from environ import Env

from docurba.utils.enums import DocurbaEnvironment

env = Env()
env.smart_cast = False

#########################################
############ Django settings ############
#########################################

BASE_DIR = Path(__file__).resolve().parent.parent.parent
APPS_DIR = BASE_DIR / "docurba"
EXPORTS_DIR = env.str("SCRIPT_EXPORT_PATH", default=f"{BASE_DIR}/exports")
IMPORTS_DIR = env.str("IMPORTS_DIR", default=f"{BASE_DIR}/imports")

SECRET_KEY = env.str("SECRET_KEY", default="local_secret_key")
DEBUG = False
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])

DOCURBA_ENVIRONMENT = DocurbaEnvironment(env.str("DOCURBA_ENVIRONMENT", default="PROD"))
DOCURBA_PROTOCOL = "https"
DOCURBA_FQDN = env.str("DOCURBA_FQDN", default="docurba.beta.gouv.fr")
SLACK_TECH_MONITORING_URL = env.str("SLACK_TECH_MONITORING_URL", default="")

# Application definition

INSTALLED_APPS = [
    # Must be above django.contrib.admin
    "pghistory.admin",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.postgres",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_filters",
    "pgtrigger",
    "pghistory",
    "docurba.core",
    "docurba.surveys",
    "docurba.territorial_authorities",
    "docurba.users",
    "docurba.api",
    "docurba.geo",
    "docurba.history",
]

MIDDLEWARE = [
    "django_datadog_logger.middleware.request_id.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    # https://django-pghistory.readthedocs.io/en/3.9.2/module/#pghistory.middleware.HistoryMiddleware
    "pghistory.middleware.HistoryMiddleware",
    # Final logger
    "django_datadog_logger.middleware.error_log.ErrorLoggingMiddleware",
    "django_datadog_logger.middleware.request_log.RequestLoggingMiddleware",
]

ROOT_URLCONF = "config.urls"
STORAGES = {
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage",
    },
}

# Both Supabase and Scalingo expose database configuration as a single environment variable:
# its connection URL.
# See https://doc.scalingo.com/databases/postgresql/shared-resources/getting-started/connecting
# In test, the `DATABASE_URL` is not set because we create another database to mirror the production schema.
# But DATABASE_URL still needs a defaut value because base settings are imported first before being overriden.

DATABASES = {
    "default": {
        **env.db(
            "DATABASE_URL",
            default="postgresql://postgres:postgres@127.0.0.1:54322/postgres",
        ),
        # default None: leave the connection open between requests.
        "CONN_MAX_AGE": env.int("CONN_MAX_AGE", default=None),
        "CONN_HEALTH_CHECK": True,
    }
}

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [APPS_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Password validation
# https://docs.djangoproject.com/en/5.1/ref/settings/#auth-password-validators
# https://www.cnil.fr/fr/mots-de-passe-recommandations-pour-maitriser-sa-securite
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {
            "min_length": 16,
        },
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {"NAME": "docurba.utils.password_validation.CnilCompositionPasswordValidator"},
]


# Internationalization
# https://docs.djangoproject.com/en/5.1/topics/i18n/

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Europe/Paris"


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.1/howto/static-files/

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "static" / "collected"

# Default primary key field type
# https://docs.djangoproject.com/en/5.1/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
INTERNAL_IPS = ["127.0.0.1"]

CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = (
    "HTTP_X_FORWARDED_PROTO",
    "https",
)  # see https://docs.djangoproject.com/en/6.0/ref/settings/#std-setting-SECURE_PROXY_SSL_HEADER
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {"()": "django_datadog_logger.formatters.datadog.DataDogJSONFormatter"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "json"},
        "null": {"class": "logging.NullHandler"},
    },
    "loggers": {
        "": {"handlers": ["console"], "level": "INFO"},
    },
}

SENDGRID_API_KEY = env.str("SENDGRID_API_KEY", default="")

MAILERS = {
    "default": {
        "BACKEND": "sendgrid_backend.SendgridBackend",
    },
}
DEFAULT_FROM_EMAIL = env.str(
    "DEFAULT_FROM_EMAIL", default="contact@docurba.beta.gouv.fr"
)

#####################################################
############ External libraries settings ############
#####################################################
sentry_sdk.init(
    dsn=env.str("SENTRY_DSN", default=""),
    # Set traces_sample_rate to 1.0 to capture 100%
    # of transactions for tracing.
    traces_sample_rate=1.0,
    # To set a uniform sample rate
    # Set profiles_sample_rate to 1.0 to profile 100%
    # of sampled transactions.
    # We recommend adjusting this value in production.
    profiles_sample_rate=1.0,
)
PGHISTORY_ADMIN_MODEL = "history.Change"

##########################################
############ Docurba settings ############
##########################################

UPSTREAM_NUXT = env.str("UPSTREAM_NUXT", default="http://localhost:3000")
CREATE_UNMANAGED_TABLES = False
REST_FRAMEWORK = {
    "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend",),
    "DEFAULT_PAGINATION_CLASS": "docurba.api.paginators.DocurbaPagination",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "docurba.api.auth.SupabaseAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "docurba.api.permissions.IsVerified",
    ],
    "PAGE_SIZE": 200,
}
SYSTEM_PROFILE_IDS = env.list("SYSTEM_PROFILE_IDS", default=[])

##########################################
############ Supabase settings ############
##########################################

SUPABASE_URL = env.str("SUPABASE_URL", default="http://127.0.0.1:54321")
SUPABASE_ANON_KEY = env.str("SUPABASE_ANON_KEY", default="dumb_key")

AUTH_USER_MODEL = "users.User"

####################################################
############ External services settings ############
####################################################

PIPEDRIVE_TOKEN = env.str("PIPEDRIVE_TOKEN", default="")
PIPEDRIVE_URL = env.str("PIPEDRIVE_URL", default="https://api.pipedrive.com/api/v2")
