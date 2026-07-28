import os
import datetime
from sqlalchemy.pool import StaticPool


class Config:
    """
    Base configuration.
    SECRET_KEY is used by Flask-WTF to sign CSRF tokens and by Flask-Login
    to sign session cookies.  Change this to a random value before any
    real deployment.
    """
    SECRET_KEY = os.environ.get('SECRET_KEY', 'change-me-before-going-live')
    SQLALCHEMY_DATABASE_URI = 'sqlite:///budget.db'   # file created in instance/
    SQLALCHEMY_TRACK_MODIFICATIONS = False             # suppresses a deprecation warning

    # ── Session-cookie hardening ──────────────────────────────────────
    # HTTPONLY  → JavaScript cannot read the cookie, mitigating XSS theft.
    # SAMESITE  → 'Lax' stops the cookie being sent on cross-site POSTs,
    #             adding defence-in-depth against CSRF.
    # SECURE    → only send the cookie over HTTPS.  Driven by an env var so
    #             local HTTP development still works; set SESSION_COOKIE_SECURE=1
    #             in production.
    # The session also expires after 30 minutes of inactivity (NFR-01).
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', '0') == '1'
    PERMANENT_SESSION_LIFETIME = datetime.timedelta(minutes=30)

    # ── Account-lockout policy ────────────────────────────────────────
    MAX_LOGIN_ATTEMPTS = 5          # failures before lockout
    LOCKOUT_MINUTES = 15            # how long an account stays locked


class TestingConfig(Config):
    """
    Separate config used only when running pytest.
    Key differences from Config:
      - TESTING = True  → Flask surfaces errors rather than swallowing them
      - In-memory SQLite with StaticPool so every request shares the same DB
      - CSRF disabled so test POSTs don't need to generate valid tokens
    """
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_ENGINE_OPTIONS = {
        'connect_args': {'check_same_thread': False},
        'poolclass': StaticPool,      # single connection → in-memory DB is shared
    }
    WTF_CSRF_ENABLED = False
    MAX_LOGIN_ATTEMPTS = 5
    LOCKOUT_MINUTES = 15
