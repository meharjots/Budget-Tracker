"""
Tests for FR-03 (add / edit / delete transactions).

We use the logged_in_client fixture so each request arrives as an
authenticated user.  The test_user fixture creates a 'Food' category
that we can reference in POST data.
"""
import datetime
from decimal import Decimal

from app import db
from app.models import Transaction, Category


def _get_cat_id(app, user_id):
    """Helper: retrieve the test category's ID within an app context."""
    with app.app_context():
        cat = Category.query.filter_by(user_id=user_id).first()
        return cat.category_id


def test_add_transaction_success(app, logged_in_client, test_user):
    """FR-03: A logged-in user can successfully add a transaction."""
    cat_id = _get_cat_id(app, test_user)

    response = logged_in_client.post('/transactions/add', data={
        'date':     '2025-06-01',
        'type':     'expense',
        'amount':   '25.50',
        'category': str(cat_id),
        'note':     'Coffee and lunch',
    }, follow_redirects=True)

    assert response.status_code == 200

    with app.app_context():
        txn = Transaction.query.filter_by(note='Coffee and lunch').first()
        assert txn is not None
        assert float(txn.amount) == 25.50
        assert txn.type == 'expense'


def test_add_transaction_missing_date_fails(app, logged_in_client, test_user):
    """FR-03: Submitting a transaction without a date is rejected."""
    cat_id = _get_cat_id(app, test_user)

    response = logged_in_client.post('/transactions/add', data={
        # 'date' deliberately omitted
        'type':     'expense',
        'amount':   '10.00',
        'category': str(cat_id),
    })
    # Form re-renders (200) — no redirect means validation failed
    assert response.status_code == 200

    with app.app_context():
        assert Transaction.query.count() == 0


def test_add_transaction_zero_amount_fails(app, logged_in_client, test_user):
    """FR-03: Amount of zero is rejected (must be > 0)."""
    cat_id = _get_cat_id(app, test_user)

    response = logged_in_client.post('/transactions/add', data={
        'date':     '2025-06-01',
        'type':     'expense',
        'amount':   '0.00',
        'category': str(cat_id),
    })
    assert response.status_code == 200

    with app.app_context():
        assert Transaction.query.count() == 0


def test_delete_transaction(app, logged_in_client, test_user):
    """FR-03: A user can delete their own transaction."""
    # Insert a transaction directly via the ORM
    with app.app_context():
        cat_id = _get_cat_id(app, test_user)
        txn = Transaction(
            user_id=test_user, category_id=cat_id,
            date=datetime.date(2025, 6, 1),
            amount=Decimal('15.00'), type='expense', note='to delete'
        )
        db.session.add(txn)
        db.session.commit()
        txn_id = txn.transaction_id

    response = logged_in_client.post(
        f'/transactions/delete/{txn_id}',
        follow_redirects=True
    )
    assert response.status_code == 200

    with app.app_context():
        assert Transaction.query.get(txn_id) is None


def test_unauthenticated_add_redirects(client):
    """Security: an anonymous POST to /transactions/add is redirected to login."""
    response = client.post('/transactions/add', data={})
    assert response.status_code == 302
    assert 'login' in response.headers['Location']


def _seed_three(app, user_id):
    """Helper: insert three transactions with distinct notes for search tests."""
    with app.app_context():
        cat_id = _get_cat_id(app, user_id)
        db.session.add_all([
            Transaction(user_id=user_id, category_id=cat_id,
                        date=datetime.date(2025, 6, 1),
                        amount=Decimal('750.00'), type='expense', note='Monthly rent'),
            Transaction(user_id=user_id, category_id=cat_id,
                        date=datetime.date(2025, 6, 2),
                        amount=Decimal('40.00'), type='expense', note='Weekly groceries'),
            Transaction(user_id=user_id, category_id=cat_id,
                        date=datetime.date(2025, 6, 3),
                        amount=Decimal('1800.00'), type='income', note='June salary'),
        ])
        db.session.commit()


def test_search_matches_note(app, logged_in_client, test_user):
    """FR-03: Searching by note text returns only matching transactions."""
    _seed_three(app, test_user)
    response = logged_in_client.get('/transactions/?q=rent')
    assert b'Monthly rent' in response.data
    assert b'Weekly groceries' not in response.data
    assert b'June salary' not in response.data


def test_filter_by_type_income(app, logged_in_client, test_user):
    """FR-03: Filtering by type=income returns only income rows."""
    _seed_three(app, test_user)
    response = logged_in_client.get('/transactions/?type=income')
    assert b'June salary' in response.data
    assert b'Monthly rent' not in response.data


def test_search_no_results(app, logged_in_client, test_user):
    """A search with no matches shows the 'no match' empty state."""
    _seed_three(app, test_user)
    response = logged_in_client.get('/transactions/?q=zzzznomatch')
    assert b'No transactions match your search' in response.data


def test_pagination_limits_rows_per_page(app, logged_in_client, test_user):
    """
    With per_page=10, inserting 12 transactions means page 1 shows 10 rows
    and a second page exists.  We verify the pagination object behaves.
    """
    with app.app_context():
        cat_id = _get_cat_id(app, test_user)
        for i in range(12):
            db.session.add(Transaction(
                user_id=test_user, category_id=cat_id,
                date=datetime.date(2025, 6, 1) + datetime.timedelta(days=i),
                amount=Decimal('10.00'), type='expense', note=f'Item {i}'))
        db.session.commit()

    # Page 1 should exist and show the "Page 1 of 2" indicator
    page1 = logged_in_client.get('/transactions/?page=1')
    assert b'Page 1 of 2' in page1.data

    # Page 2 should exist and contain the oldest item (Item 0)
    page2 = logged_in_client.get('/transactions/?page=2')
    assert b'Item 0' in page2.data
