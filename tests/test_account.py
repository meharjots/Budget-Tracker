"""Tests for GDPR data export and secure account deletion."""
import datetime
import json
from decimal import Decimal

from app import db
from app.models import User, Category, Transaction, RecurringTemplate
from app.account.service import AccountService


def _seed_account(app, user_id):
    """Give the test user a category, a transaction, and a template."""
    with app.app_context():
        cat = Category.query.filter_by(user_id=user_id).first()
        db.session.add_all([
            Transaction(user_id=user_id, category_id=cat.category_id,
                        date=datetime.date(2025, 6, 1), amount=Decimal('20.00'),
                        type='expense', note='x'),
            RecurringTemplate(user_id=user_id, category_id=cat.category_id,
                              day_of_month=1, amount=Decimal('50.00'),
                              type='expense', note='r', active=True),
        ])
        db.session.commit()


def test_export_contains_all_sections(app, test_user):
    _seed_account(app, test_user)
    with app.app_context():
        data = AccountService.export_user_data(test_user)
    assert set(data) >= {'account', 'categories', 'transactions',
                         'recurring_templates', 'exported_at'}
    assert len(data['transactions']) == 1
    assert len(data['recurring_templates']) == 1


def test_export_route_downloads_json(app, logged_in_client, test_user):
    _seed_account(app, test_user)
    resp = logged_in_client.get('/account/export')
    assert resp.status_code == 200
    assert resp.content_type == 'application/json'
    payload = json.loads(resp.data)
    assert payload['account']['email'] == 'test@example.com'


def test_delete_removes_all_user_data(app, test_user):
    _seed_account(app, test_user)
    with app.app_context():
        AccountService.delete_user_account(test_user)
        assert User.query.get(test_user) is None
        assert Transaction.query.filter_by(user_id=test_user).count() == 0
        assert Category.query.filter_by(user_id=test_user).count() == 0
        assert RecurringTemplate.query.filter_by(user_id=test_user).count() == 0


def test_delete_route_requires_correct_password(app, logged_in_client, test_user):
    """Wrong password must NOT delete the account."""
    resp = logged_in_client.post('/account/delete', data={
        'password': 'WrongPassword', 'confirm': 'y'},
        follow_redirects=True)
    assert b'Incorrect password' in resp.data
    with app.app_context():
        assert User.query.get(test_user) is not None


def test_delete_route_with_correct_password(app, logged_in_client, test_user):
    """Correct password deletes the account and logs the user out."""
    resp = logged_in_client.post('/account/delete', data={
        'password': 'Password1!', 'confirm': 'y'},
        follow_redirects=True)
    assert resp.status_code == 200
    with app.app_context():
        assert User.query.get(test_user) is None
