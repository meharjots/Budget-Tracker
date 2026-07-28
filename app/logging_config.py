"""
Logging configuration.

Two separate loggers are set up:

* the **application logger** (Flask's ``app.logger``) captures general
  runtime events and errors to ``logs/app.log``;
* a dedicated **audit logger** records security-relevant actions
  (logins, logouts, registrations, and transaction create/edit/delete)
  to ``logs/audit.log``.

Keeping the audit trail in its own file makes it easy to review who did
what, without it being drowned out by ordinary application chatter — a
common requirement in financial software.
"""
import logging
import os
from logging.handlers import RotatingFileHandler


def configure_logging(app) -> logging.Logger:
    """
    Attach rotating file handlers to the app and create the audit logger.

    :param app: the Flask application instance.
    :returns: the configured audit logger.
    """
    logs_dir = os.path.join(app.root_path, '..', 'logs')
    os.makedirs(logs_dir, exist_ok=True)

    fmt = logging.Formatter(
        '%(asctime)s %(levelname)s [%(name)s] %(message)s')

    # ── Application log ───────────────────────────────────────────────
    app_handler = RotatingFileHandler(
        os.path.join(logs_dir, 'app.log'),
        maxBytes=1_000_000, backupCount=3)
    app_handler.setFormatter(fmt)
    app_handler.setLevel(logging.INFO)
    app.logger.addHandler(app_handler)
    app.logger.setLevel(logging.INFO)

    # ── Audit log (separate file, propagate=False to keep it isolated) ─
    audit = logging.getLogger('audit')
    audit.setLevel(logging.INFO)
    audit.propagate = False
    if not audit.handlers:           # avoid duplicate handlers on re-create
        audit_handler = RotatingFileHandler(
            os.path.join(logs_dir, 'audit.log'),
            maxBytes=1_000_000, backupCount=5)
        audit_handler.setFormatter(fmt)
        audit.addHandler(audit_handler)

    return audit


def audit_log(message: str) -> None:
    """
    Write one line to the audit log.

    Looked up by name so any module can call it without importing the
    logger instance directly.

    :param message: the event description, e.g. "login success user=3".
    """
    logging.getLogger('audit').info(message)
