"""Réglages Django de Teachers.

Toutes les valeurs sensibles viennent de variables d'environnement (voir .env.example).
"""
import os
from datetime import timedelta
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(force: bool = False) -> None:
    """Lit le fichier .env (racine du projet ou dossier backend) sans écraser les variables déjà définies.

    En production, les variables sont fournies par le serveur ; le fichier .env sert au poste de développement.
    Ignoré pendant les tests (pytest) pour que la suite ne dépende pas des clés locales.
    """
    import sys

    if not force and ("pytest" in sys.modules or os.environ.get("TEACHERS_SKIP_DOTENV")):
        return
    for path in (BASE_DIR.parent / ".env", BASE_DIR / ".env"):
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip().removeprefix("export ").strip(), value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            os.environ.setdefault(key, value)


_load_dotenv()


def env(key: str, default: str | None = None) -> str | None:
    return os.environ.get(key, default)


def env_bool(key: str, default: bool = False) -> bool:
    return env(key, str(default)).lower() in {"1", "true", "yes", "on"}


SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-insecure-change-me-0123456789abcdefghijklmnop")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]
CSRF_TRUSTED_ORIGINS = [o for o in env("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Modules Teachers (un module = une app)
    "apps.core",         # M00 Noyau
    "apps.accounts",     # M01 Identité & accès
    "apps.profiles",     # M02 Profils & foyers
    "apps.referential",  # M03 Référentiel pédagogique
    "apps.audit",        # M05 Audit & conformité
    "apps.recruitment",  # M10 Recrutement & vérification des tuteurs
    "apps.catalog",      # M11 Catalogue & offres
    "apps.diagnostics",  # M12 Diagnostic & positionnement
    "apps.notifications",  # M04 Notifications (in-app, push, e-mail)
    "apps.matching",     # M13 Matching & affectation
    "apps.scheduling",   # M14 Disponibilités, créneaux, calendrier
    "apps.tracking",     # M15 Suivi des séances (code élève, début/fin, compte rendu)
    "apps.billing",      # M19 Paiements manuels
    "apps.support",      # M21 Support & litiges
    "apps.finance",      # M23 Finance & comptabilité
    "apps.chat",         # M24 Messagerie interne & groupes
    "apps.progress",     # M16 Suivi pédagogique & progression
    "apps.assessments",  # M17 Évaluations à domicile
    "apps.documents",    # M18 Documentation & épreuves
    "apps.reviews",      # M20 Avis & réputation
    "apps.ai",           # M40 Passerelle IA
    "apps.contests",     # M30 Concours, M31 Tests blancs, M42 Plans de préparation
    "apps.assistant",    # M44 Assistant IA Direction
    "apps.campus",       # M32 Section universitaire (étudiants, demandes de services)
    "apps.tutoring_ai",  # M41 Assistant élève, M43 Copilote tuteur
    "apps.staffing",     # M14 Emplois du temps, absences, remplacements
    "apps.demo",         # Mode démo (données fictives réversibles)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.CorrelationIdMiddleware",
    "apps.accounts.mfa.AdminMFAMiddleware",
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
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL", f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
        conn_max_age=60,
    )
}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Langue et fuseau : français au lancement, dates stockées en UTC, affichées à Douala.
LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français"), ("en", "English")]
TIME_ZONE = "Africa/Douala"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Jetons d'accès de l'API (PWA)
JWT_SECRET = env("JWT_SECRET", SECRET_KEY)
JWT_ACCESS_TTL = timedelta(hours=int(env("JWT_ACCESS_TTL_HOURS", "12")))

# Sécurité des PIN à 4 chiffres : verrouillage après N échecs
PIN_MAX_ATTEMPTS = int(env("PIN_MAX_ATTEMPTS", "5"))
PIN_LOCK_MINUTES = int(env("PIN_LOCK_MINUTES", "15"))

# Recrutement des tuteurs
TUTOR_PROBATION_DAYS = int(env("TUTOR_PROBATION_DAYS", "30"))
UPLOAD_MAX_BYTES = int(env("UPLOAD_MAX_MB", "10")) * 1024 * 1024
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", str(BASE_DIR / "private_media")))

# Double authentification (TOTP) obligatoire pour le back-office
ADMIN_MFA_REQUIRED = env_bool("ADMIN_MFA_REQUIRED", True)

# OTP SMS (vérification du téléphone parent)
OTP_TTL_MINUTES = int(env("OTP_TTL_MINUTES", "10"))
OTP_MAX_ATTEMPTS = int(env("OTP_MAX_ATTEMPTS", "5"))
SMS_BACKEND = env("SMS_BACKEND", "apps.core.sms.ConsoleSmsBackend")
# Canal du code de vérification à l'inscription : "email" au lancement, "sms" plus tard.
VERIFICATION_CHANNEL = env("VERIFICATION_CHANNEL", "email")

# E-mails transactionnels
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Teachers <no-reply@teachers.cm>")
PUBLIC_APP_URL = env("PUBLIC_APP_URL", "http://localhost:5173")

# Notifications push (Web Push, clés VAPID : python manage.py generate_vapid_keys)
VAPID_PUBLIC_KEY = env("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = env("VAPID_PRIVATE_KEY", "")
VAPID_SUBJECT = env("VAPID_SUBJECT", "mailto:contact@teachers.cm")

# Celery (tâches de fond : rappels, événements)
CELERY_BROKER_URL = env("REDIS_URL", "redis://localhost:6379/0")
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", True)
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "generer-seances": {"task": "apps.scheduling.tasks.generate_upcoming_sessions", "schedule": 60 * 60 * 6},
    "rappels-seances": {"task": "apps.scheduling.tasks.send_session_reminders", "schedule": 60 * 10},
    "surveillance-seances": {"task": "apps.tracking.tasks.watch_sessions", "schedule": 60 * 5},
    "facturation-quotidienne": {"task": "apps.billing.tasks.daily_billing", "schedule": 60 * 60 * 6},
    "rapports-mensuels": {"task": "apps.progress.tasks.monthly_reports", "schedule": 60 * 60 * 12},
    "alertes-concours": {"task": "apps.contests.tasks.daily_contest_jobs", "schedule": 60 * 60 * 6},
}

# --- IA (M40) ---
# "fake" : réponses déterministes sans réseau (dev, tests, panne). "anthropic" : API Claude.
AI_PROVIDER = env("AI_PROVIDER", "fake")
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", "")
# Fournisseurs gratuits compatibles OpenAI : "groq" (recommandé pour démarrer), "gemini", "mistral",
# ou "openai_compat" avec AI_BASE_URL. Clé dans AI_API_KEY.
AI_API_KEY = env("AI_API_KEY", "")
AI_BASE_URL = env("AI_BASE_URL", "")
_DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "groq": "openai/gpt-oss-120b",
                   "gemini": "gemini-2.5-flash", "mistral": "mistral-small-latest"}
AI_MODEL = env("AI_MODEL") or _DEFAULT_MODELS.get(AI_PROVIDER, "")
AI_TIMEOUT_SECONDS = int(env("AI_TIMEOUT_SECONDS", "30"))
DOCUMENT_MAX_MB = int(env("DOCUMENT_MAX_MB", "15"))
# Horizon de génération des séances à partir des créneaux hebdomadaires
SCHEDULING_HORIZON_DAYS = int(env("SCHEDULING_HORIZON_DAYS", "21"))
# Suivi des séances (M15)
SESSION_START_WINDOW_MINUTES = int(env("SESSION_START_WINDOW_MINUTES", "30"))  # démarrage possible 30 min avant
SESSION_LATE_GRACE_MINUTES = int(env("SESSION_LATE_GRACE_MINUTES", "15"))
SESSION_DISPUTE_HOURS = int(env("SESSION_DISPUTE_HOURS", "24"))
SESSION_CODE_MAX_ATTEMPTS = 5

# Paiements (M19) — règles décidées avec la direction
PAYMENT_DUE_DAY = 5                 # le mois M se paie au plus tard le 5 du mois M+1
PAYMENT_REMINDER_DAYS = (25, "last", 5)
DEROGATION_OPTIONS = (5, 10, 15)    # jours de prolongation possibles
PENALTY_RATE_PERCENT = int(env("PENALTY_RATE_PERCENT", "25"))
PENALTY_TUTOR_SHARE_PERCENT = int(env("PENALTY_TUTOR_SHARE_PERCENT", "0"))  # décision en attente : 0 = tout à Teachers

# Délai minimum pour annuler une séance (heures)
SCHEDULING_CANCEL_NOTICE_HOURS = int(env("SCHEDULING_CANCEL_NOTICE_HOURS", "12"))

# Sécurité en production
if not DEBUG:
    from django.core.exceptions import ImproperlyConfigured

    if SECRET_KEY.startswith("dev-insecure") or len(SECRET_KEY) < 40:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY manquante ou trop courte (production).")
    SECURE_CONTENT_TYPE_NOSNIFF = True
    # La redirection HTTP → HTTPS est faite par Caddy ; la préinscription HSTS est facultative.
    SILENCED_SYSTEM_CHECKS = ["security.W008", "security.W021"]
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}
