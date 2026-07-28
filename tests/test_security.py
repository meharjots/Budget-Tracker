"""Tests for security hardening and error handling."""
from app import db
from app.models import User


def test_password_complexity_rejected(client):
    """Registration rejects a password with no uppercase/number."""
    resp = client.post('/auth/register', data={
        'name': 'Weak', 'email': 'weak@example.com',
        'password': 'alllowercase', 'confirm': 'alllowercase',
    }, follow_redirects=True)
    # Form re-renders with a complexity error rather than redirecting to login
    assert (b'uppercase' in resp.data or b'number' in resp.data
            or b'lowercase' in resp.data)


def test_password_complexity_accepted(client):
    """A compliant password registers successfully."""
    resp = client.post('/auth/register', data={
        'name': 'Strong', 'email': 'strong@example.com',
        'password': 'StrongPass1', 'confirm': 'StrongPass1',
    }, follow_redirects=True)
    assert b'Log In' in resp.data


def test_account_lockout_after_repeated_failures(app, client, test_user):
    """After 5 bad attempts the account locks and rejects further logins."""
    for _ in range(5):
        client.post('/auth/login', data={
            'email': 'test@example.com', 'password': 'WrongPassword',
        })
    with app.app_context():
        user = User.query.filter_by(email='test@example.com').first()
        assert user.is_locked()

    # Even the CORRECT password is refused while locked
    resp = client.post('/auth/login', data={
        'email': 'test@example.com', 'password': 'Password1!',
    }, follow_redirects=True)
    assert b'locked' in resp.data.lower()


def test_successful_login_resets_failure_counter(app, client, test_user):
    """A bad attempt then a good one should clear the failure counter."""
    client.post('/auth/login', data={
        'email': 'test@example.com', 'password': 'WrongPassword'})
    client.post('/auth/login', data={
        'email': 'test@example.com', 'password': 'Password1!'},
        follow_redirects=True)
    with app.app_context():
        user = User.query.filter_by(email='test@example.com').first()
        assert user.failed_logins == 0
        assert user.locked_until is None


def test_404_page(logged_in_client):
    """An unknown URL returns the branded 404 page."""
    resp = logged_in_client.get('/this/does/not/exist')
    assert resp.status_code == 404
    assert b'404' in resp.data


def test_secure_cookie_config(app):
    """Session cookies are configured with hardening flags."""
    assert app.config['SESSION_COOKIE_HTTPONLY'] is True
    assert app.config['SESSION_COOKIE_SAMESITE'] == 'Lax'
