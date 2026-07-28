"""
Tests for FR-08 (recurring transactions).

The key behaviour to verify is idempotency: generating twice in the same
month must not create duplicate transactions.
"""
import datetime
from decimal import Decimal

from app import db
from app.models import RecurringTemplate, Transaction, Category


def _make_template(app, user_id, day=1, amount='750.00', type_='expense'):
    """Insert one active recurring template and return its id."""
    with app.app_context():
        cat = Category.query.filter_by(user_id=user_id).first()
        tmpl = RecurringTemplate(
            user_id=user_id, category_id=cat.category_id,
            day_of_month=day, amount=Decimal(amount), type=type_,
            note='Monthly rent', active=True)
        db.session.add(tmpl)
        db.session.commit()
        return tmpl.template_id


def test_generate_creates_transaction(app, logged_in_client, test_user):
    """FR-08: Generating creates a transaction from an active template."""
    _make_template(app, test_user)

    logged_in_client.post('/recurring/generate', follow_redirects=True)

    with app.app_context():
        # One transaction should now exist, linked to the template
        txns = Transaction.query.filter_by(user_id=test_user).all()
        assert len(txns) == 1
        assert txns[0].template_id is not None


def test_generate_is_idempotent(app, logged_in_client, test_user):
    """FR-08: Generating twice in one month must NOT duplicate transactions."""
    _make_template(app, test_user)

    logged_in_client.post('/recurring/generate', follow_redirects=True)
    logged_in_client.post('/recurring/generate', follow_redirects=True)  # again

    with app.app_context():
        assert Transaction.query.filter_by(user_id=test_user).count() == 1


def test_paused_template_does_not_generate(app, logged_in_client, test_user):
    """A paused (inactive) template should be skipped during generation."""
    tmpl_id = _make_template(app, test_user)
    with app.app_context():
        tmpl = RecurringTemplate.query.get(tmpl_id)
        tmpl.active = False
        db.session.commit()

    logged_in_client.post('/recurring/generate', follow_redirects=True)

    with app.app_context():
        assert Transaction.query.filter_by(user_id=test_user).count() == 0
