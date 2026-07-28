from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_wtf.csrf import CSRFProtect
from flask_login import LoginManager
from config import Config

# ---------------------------------------------------------------------------
# Extension instances — created here WITHOUT being tied to a specific app.
# This is the Flask "application factory" pattern: extensions are attached
# to the app inside create_app(), not at module level.  This makes testing
# easy because you can create multiple app instances with different configs.
# ---------------------------------------------------------------------------
db = SQLAlchemy()
bcrypt = Bcrypt()
csrf = CSRFProtect()
login_manager = LoginManager()


def create_app(config_class=Config):
    """
    Application factory.
    Called once at startup (run.py) or once per test (conftest.py).
    """
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Attach each extension to this specific app instance
    db.init_app(app)
    bcrypt.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    # If a route requires @login_required and the user is NOT logged in,
    # Flask-Login redirects to this endpoint instead of raising a 401.
    login_manager.login_view = 'auth.login'
    login_manager.login_message_category = 'info'

    # Register blueprints — each blueprint owns one feature area
    from app.auth.routes import auth
    app.register_blueprint(auth)

    from app.transactions.routes import transactions
    app.register_blueprint(transactions)

    from app.categories.routes import categories
    app.register_blueprint(categories)

    from app.reports.routes import reports
    app.register_blueprint(reports)

    from app.recurring.routes import recurring
    app.register_blueprint(recurring)

    from app.account.routes import account
    app.register_blueprint(account)

    from app.imports.routes import imports
    app.register_blueprint(imports)

    # Structured application + audit logging (skipped under testing to keep
    # the test output clean and avoid creating log files during CI)
    if not app.config.get('TESTING'):
        from app.logging_config import configure_logging
        configure_logging(app)

    # Branded 404 / 403 / 500 error pages
    from app.errors import register_error_handlers
    register_error_handlers(app)

    # Make the session honour PERMANENT_SESSION_LIFETIME (30-min idle expiry)
    @app.before_request
    def _make_session_permanent():
        from flask import session
        session.permanent = True

    # Create all database tables (safe to call repeatedly; does nothing if
    # tables already exist)
    with app.app_context():
        db.create_all()

    return app
