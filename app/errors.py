"""
Application-wide error handlers.

Registering these on the app means users see a branded, friendly page for
404 (not found), 403 (forbidden), and 500 (server error) instead of Flask's
default white error screen.  The 500 handler also rolls back the database
session so a failed request cannot leave a half-finished transaction behind.
"""
from flask import render_template
from app import db


def register_error_handlers(app) -> None:
    """Attach the 404/403/500 handlers to the given Flask app."""

    @app.errorhandler(404)
    def not_found(error):
        return render_template('errors/404.html'), 404

    @app.errorhandler(403)
    def forbidden(error):
        return render_template('errors/403.html'), 403

    @app.errorhandler(500)
    def server_error(error):
        # Roll back any pending DB changes from the failed request so the
        # connection is clean for the next one.
        db.session.rollback()
        app.logger.error(f'Server error: {error}')
        return render_template('errors/500.html'), 500
