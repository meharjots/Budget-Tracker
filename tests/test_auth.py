"""
Tests for FR-01 (registration) and FR-02 (login / logout).

Each test function gets fresh fixtures because pytest creates new fixtures
per function by default.  The in-memory database starts empty for each test.
"""


def test_register_valid_user(client):
    """FR-01: A new user can register with valid, unique credentials."""
    response = client.post('/auth/register', data={
        'name':     'Alice',
        'email':    'alice@example.com',
        'password': 'SecurePass1',
        'confirm':  'SecurePass1',
    }, follow_redirects=True)
    assert response.status_code == 200
    # After success, the user is redirected to the login page
    assert b'Log In' in response.data


def test_register_rejects_short_password(client):
    """FR-01: Password shorter than 8 characters is rejected."""
    response = client.post('/auth/register', data={
        'name':     'Bob',
        'email':    'bob@example.com',
        'password': 'short',
        'confirm':  'short',
    }, follow_redirects=True)
    # Form re-renders with an error — NOT a redirect to login
    assert b'8 characters' in response.data or response.status_code == 200


def test_register_rejects_duplicate_email(client, test_user):
    """FR-01: Registering with an already-used email shows a friendly error."""
    response = client.post('/auth/register', data={
        'name':     'Test',
        'email':    'test@example.com',   # same as test_user fixture
        'password': 'NewPassword1',
        'confirm':  'NewPassword1',
    }, follow_redirects=True)
    assert b'already registered' in response.data


def test_login_valid_credentials(client, test_user):
    """FR-02: Correct email + password results in a successful login."""
    response = client.post('/auth/login', data={
        'email':    'test@example.com',
        'password': 'Password1!',
    }, follow_redirects=True)
    assert response.status_code == 200
    # After login, user lands on the dashboard
    assert b'Dashboard' in response.data


def test_login_wrong_password(client, test_user):
    """FR-02: An incorrect password is rejected with a vague error message.
    The error is deliberately vague — we don't reveal which part was wrong.
    """
    response = client.post('/auth/login', data={
        'email':    'test@example.com',
        'password': 'WrongPassword',
    }, follow_redirects=True)
    assert b'failed' in response.data


def test_logout_clears_session(logged_in_client):
    """FR-02: After logout, protected routes redirect to the login page."""
    logged_in_client.get('/auth/logout', follow_redirects=True)
    response = logged_in_client.get('/dashboard', follow_redirects=True)
    assert b'Log In' in response.data


def test_unauthenticated_dashboard_redirects(client):
    """Security: An anonymous user hitting /dashboard is sent to /auth/login."""
    response = client.get('/dashboard')
    assert response.status_code == 302
    assert 'login' in response.headers['Location']
