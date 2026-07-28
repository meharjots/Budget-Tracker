"""
Unit tests for ReportService.

These test the service layer directly — no HTTP client needed.
This is possible precisely because we separated business logic from routes.
"""
import datetime
from decimal import Decimal

from app import db
from app.models import Transaction, Category
from app.reports.service import ReportService


def test_monthly_summary_empty(app, test_user):
    """ReportService returns zeros when there are no transactions."""
    with app.app_context():
        summary = ReportService.get_monthly_summary(test_user, 2025, 1)

    assert summary['income']  == 0.0
    assert summary['expense'] == 0.0
    assert summary['net']     == 0.0
    assert summary['by_category'] == []


def test_monthly_summary_correct_totals(app, test_user):
    """ReportService correctly sums income and expenses for a given month."""
    with app.app_context():
        cat_id = Category.query.filter_by(user_id=test_user).first().category_id

        db.session.add_all([
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 3, 1),
                        amount=Decimal('1200.00'), type='income', note='Salary'),
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 3, 10),
                        amount=Decimal('300.00'), type='expense', note='Rent'),
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 3, 15),
                        amount=Decimal('80.00'), type='expense', note='Food'),
        ])
        db.session.commit()

        summary = ReportService.get_monthly_summary(test_user, 2025, 3)

    assert summary['income']  == 1200.0
    assert summary['expense'] == 380.0        # 300 + 80
    assert summary['net']     == 820.0        # 1200 − 380


def test_monthly_summary_excludes_other_months(app, test_user):
    """Transactions in a different month must not appear in the requested month."""
    with app.app_context():
        cat_id = Category.query.filter_by(user_id=test_user).first().category_id

        # Transaction in April — should NOT appear in March summary
        db.session.add(Transaction(
            user_id=test_user, category_id=cat_id,
            date=datetime.date(2025, 4, 1),
            amount=Decimal('500.00'), type='income', note='April bonus'
        ))
        db.session.commit()

        summary = ReportService.get_monthly_summary(test_user, 2025, 3)

    assert summary['income'] == 0.0


def test_monthly_totals_builds_12_slots(app, test_user):
    """get_monthly_totals always returns exactly 12 entries."""
    with app.app_context():
        totals = ReportService.get_monthly_totals(test_user, 2025)

    assert len(totals) == 12
    # All months with no transactions should be 0
    assert all(m['income'] == 0.0 and m['expense'] == 0.0 for m in totals)


def test_by_category_breakdown(app, test_user):
    """The per-category expense breakdown is returned correctly."""
    with app.app_context():
        food_cat = Category.query.filter_by(user_id=test_user).first()

        rent_cat = Category(user_id=test_user, name='Rent', type='expense')
        db.session.add(rent_cat)
        db.session.commit()

        db.session.add_all([
            Transaction(user_id=test_user, category_id=food_cat.category_id,
                        date=datetime.date(2025, 5, 1),
                        amount=Decimal('120.00'), type='expense', note='Groceries'),
            Transaction(user_id=test_user, category_id=rent_cat.category_id,
                        date=datetime.date(2025, 5, 1),
                        amount=Decimal('800.00'), type='expense', note='Rent'),
        ])
        db.session.commit()

        summary = ReportService.get_monthly_summary(test_user, 2025, 5)

    names = {c['name'] for c in summary['by_category']}
    assert 'Food' in names
    assert 'Rent' in names
    assert len(summary['by_category']) == 2


def test_savings_to_date_positive(app, test_user):
    """get_savings_to_date returns a positive figure when income > expenses."""
    with app.app_context():
        cat_id = Category.query.filter_by(user_id=test_user).first().category_id
        db.session.add_all([
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 1, 1),
                        amount=Decimal('1000.00'), type='income', note='Salary'),
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 1, 15),
                        amount=Decimal('400.00'), type='expense', note='Rent'),
        ])
        db.session.commit()

        result = ReportService.get_savings_to_date(test_user, 2025, 1)

    assert result['savings'] == 600.0        # 1000 − 400
    assert result['is_positive'] is True


def test_savings_to_date_negative(app, test_user):
    """get_savings_to_date returns a negative figure when expenses > income."""
    with app.app_context():
        cat_id = Category.query.filter_by(user_id=test_user).first().category_id
        db.session.add_all([
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 1, 1),
                        amount=Decimal('200.00'), type='income', note='Part-time'),
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 1, 10),
                        amount=Decimal('500.00'), type='expense', note='Laptop'),
        ])
        db.session.commit()

        result = ReportService.get_savings_to_date(test_user, 2025, 1)

    assert result['savings'] == -300.0       # 200 − 500
    assert result['is_positive'] is False


def test_savings_accumulates_across_months(app, test_user):
    """
    Savings to date includes ALL earlier months, not just the selected one.
    Income in January should still count towards the February balance.
    """
    with app.app_context():
        cat_id = Category.query.filter_by(user_id=test_user).first().category_id
        db.session.add_all([
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 1, 1),
                        amount=Decimal('1000.00'), type='income', note='Jan salary'),
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 2, 1),
                        amount=Decimal('1000.00'), type='income', note='Feb salary'),
            Transaction(user_id=test_user, category_id=cat_id,
                        date=datetime.date(2025, 2, 5),
                        amount=Decimal('300.00'), type='expense', note='Feb rent'),
        ])
        db.session.commit()

        # By end of February: 1000 + 1000 − 300 = 1700
        result = ReportService.get_savings_to_date(test_user, 2025, 2)

    assert result['savings'] == 1700.0


def test_budget_status_under(app, test_user):
    """get_budget_status reports a category as NOT over when spending < budget."""
    with app.app_context():
        cat = Category.query.filter_by(user_id=test_user).first()
        cat.monthly_budget = Decimal('200.00')
        db.session.add(Transaction(
            user_id=test_user, category_id=cat.category_id,
            date=datetime.date(2025, 6, 5),
            amount=Decimal('150.00'), type='expense', note='Under budget'))
        db.session.commit()

        statuses = ReportService.get_budget_status(test_user, 2025, 6)

    assert len(statuses) == 1
    assert statuses[0]['over'] is False
    assert statuses[0]['spent'] == 150.0


def test_budget_status_over(app, test_user):
    """get_budget_status flags a category as over when spending > budget."""
    with app.app_context():
        cat = Category.query.filter_by(user_id=test_user).first()
        cat.monthly_budget = Decimal('100.00')
        db.session.add(Transaction(
            user_id=test_user, category_id=cat.category_id,
            date=datetime.date(2025, 6, 5),
            amount=Decimal('130.00'), type='expense', note='Over budget'))
        db.session.commit()

        statuses = ReportService.get_budget_status(test_user, 2025, 6)

    assert statuses[0]['over'] is True
    assert statuses[0]['raw_percent'] == 130
