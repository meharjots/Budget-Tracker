"""
conftest.py is auto-discovered by pytest.
Fixtures defined here are available to every test file without import.

Fixture execution order for a typical test:
  app fixture → creates app with in-memory DB and fresh tables
  client fixture → wraps app.test_client()
  test_user fixture → inserts a User + Category into the in-memory DB
  logged_in_client fixture → POSTs to /auth/login so the session is active
"""
import pytest
from flask_bcrypt import Bcrypt

from app import create_app, db
from app.models import User, Category
from config import TestingConfig


@pytest.fixture
def app():
    """
    Create a fully configured Flask app for one test function.

    TestingConfig uses:
      - sqlite:///:memory:  →  no file left on disk between tests
      - StaticPool          →  single DB connection shared across threads/requests
      - WTF_CSRF_ENABLED=False  →  no need to send CSRF tokens in test POSTs
    """
    application = create_app(TestingConfig)

    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """
    Flask's test client.  Behaves like a browser:
    - follows redirects when follow_redirects=True
    - persists session cookies between requests in the same test
    """
    return app.test_client()


@pytest.fixture
def test_user(app):
    """
    Insert a known User and one Category into the test database.
    Returns the user_id (integer) so other fixtures can reference it.

    We hash the password the same way the real route does.
    """
    with app.app_context():
        bcrypt = Bcrypt(app)
        hashed = bcrypt.generate_password_hash('Password1!').decode('utf-8')
        user = User(name='Test User', email='test@example.com', password_hash=hashed)
        db.session.add(user)
        db.session.commit()

        # Every test that uses transactions needs at least one category
        cat = Category(user_id=user.user_id, name='Food', type='expense')
        db.session.add(cat)
        db.session.commit()

        return user.user_id   # return the scalar, not the ORM object


@pytest.fixture
def logged_in_client(client, test_user):
    """
    A test client with an active login session.
    Subsequent requests from this client arrive as the test_user.
    """
    client.post('/auth/login', data={
        'email':    'test@example.com',
        'password': 'Password1!',
    }, follow_redirects=True)
    return client
