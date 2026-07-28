"""Tests for InsightsService (KPIs, comparisons, alerts)."""
import datetime
from decimal import Decimal

from app import db
from app.models import Transaction, Category
from app.reports.insights import InsightsService


def _add(uid, cat_id, amount, ttype, year, month, day=5):
    db.session.add(Transaction(
        user_id=uid, category_id=cat_id,
        date=datetime.date(year, month, day),
        amount=Decimal(str(amount)), type=ttype, note=''))


def test_highest_spending_category(app, test_user):
    with app.app_context():
        food = Category.query.filter_by(user_id=test_user).first()
        rent = Category(user_id=test_user, name='Rent', type='expense')
        db.session.add(rent); db.session.commit()
        _add(test_user, food.category_id, 50, 'expense', 2025, 6)
        _add(test_user, rent.category_id, 800, 'expense', 2025, 6)
        db.session.commit()
        top = InsightsService.highest_spending_category(test_user, 2025, 6)
    assert top['name'] == 'Rent'
    assert top['total'] == 800.0


def test_savings_rate(app, test_user):
    with app.app_context():
        cat = Category.query.filter_by(user_id=test_user).first()
        _add(test_user, cat.category_id, 1000, 'income', 2025, 6)
        _add(test_user, cat.category_id, 250, 'expense', 2025, 6)
        db.session.commit()
        rate = InsightsService.savings_rate(test_user, 2025, 6)
    assert round(rate, 1) == 75.0          # (1000-250)/1000 = 75%


def test_savings_rate_none_without_income(app, test_user):
    with app.app_context():
        rate = InsightsService.savings_rate(test_user, 2025, 6)
    assert rate is None


def test_month_on_month(app, test_user):
    with app.app_context():
        cat = Category.query.filter_by(user_id=test_user).first()
        _add(test_user, cat.category_id, 100, 'expense', 2025, 5)
        _add(test_user, cat.category_id, 150, 'expense', 2025, 6)
        db.session.commit()
        mom = InsightsService.month_on_month(test_user, 2025, 6)
    assert mom['direction'] == 'up'
    assert round(mom['change_pct']) == 50    # 100 → 150 is +50%


def test_overspending_alert_on_budget(app, test_user):
    with app.app_context():
        cat = Category.query.filter_by(user_id=test_user).first()
        cat.monthly_budget = Decimal('100.00')
        _add(test_user, cat.category_id, 130, 'expense', 2025, 6)
        db.session.commit()
        alerts = InsightsService.overspending_alerts(test_user, 2025, 6)
    assert any('over budget' in a.lower() for a in alerts)


def test_spending_trend_length(app, test_user):
    with app.app_context():
        trend = InsightsService.spending_trend(test_user, months=6)
    assert len(trend) == 6
    assert all(set(p) >= {'label', 'income', 'expense', 'net'} for p in trend)
