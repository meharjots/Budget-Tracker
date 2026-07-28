"""
InsightsService — derives human-readable financial insights from raw
transaction data.

Kept separate from ReportService so that "facts about the data" (totals,
sums) stay distinct from "interpretation of the data" (alerts, comparisons,
rates).  Both are pure query/calculation layers with no HTTP concerns, which
keeps them easy to unit-test in isolation.
"""
from __future__ import annotations

import calendar
import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, extract

from app import db
from app.models import Transaction, Category


class InsightsService:
    """Calculates KPIs, comparisons, and alerts for a user's finances."""

    # ------------------------------------------------------------------ #
    # Low-level helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _month_expense(user_id: int, year: int, month: int) -> Decimal:
        """Total expense for one user in one month."""
        return (Transaction.query
                .filter(Transaction.user_id == user_id,
                        Transaction.type == 'expense',
                        extract('year', Transaction.date) == year,
                        extract('month', Transaction.date) == month)
                .with_entities(func.sum(Transaction.amount))
                .scalar() or Decimal('0'))

    @staticmethod
    def _month_income(user_id: int, year: int, month: int) -> Decimal:
        """Total income for one user in one month."""
        return (Transaction.query
                .filter(Transaction.user_id == user_id,
                        Transaction.type == 'income',
                        extract('year', Transaction.date) == year,
                        extract('month', Transaction.date) == month)
                .with_entities(func.sum(Transaction.amount))
                .scalar() or Decimal('0'))

    # ------------------------------------------------------------------ #
    # Individual KPIs
    # ------------------------------------------------------------------ #
    @staticmethod
    def highest_spending_category(user_id: int, year: int,
                                  month: int) -> Optional[dict]:
        """
        Return the single category with the most expense this month.

        :returns: ``{'name': str, 'total': float}`` or ``None`` if there was
                  no spending in the month.
        """
        row = (db.session.query(
                    Category.name,
                    func.sum(Transaction.amount).label('total'))
               .join(Transaction, Transaction.category_id == Category.category_id)
               .filter(Transaction.user_id == user_id,
                       Transaction.type == 'expense',
                       extract('year', Transaction.date) == year,
                       extract('month', Transaction.date) == month)
               .group_by(Category.name)
               .order_by(func.sum(Transaction.amount).desc())
               .first())
        return {'name': row.name, 'total': float(row.total)} if row else None

    @staticmethod
    def average_daily_spend(user_id: int, year: int, month: int) -> float:
        """
        Average expense per day so far this month.

        For the current month we divide by the number of days elapsed; for a
        past month we divide by the full number of days in that month.  This
        avoids understating the average early in the current month.
        """
        expense = float(InsightsService._month_expense(user_id, year, month))
        today = datetime.date.today()
        if (year, month) == (today.year, today.month):
            days = today.day
        else:
            days = calendar.monthrange(year, month)[1]
        return expense / days if days else 0.0

    @staticmethod
    def savings_rate(user_id: int, year: int, month: int) -> Optional[float]:
        """
        Percentage of income kept this month: ``(income - expense) / income``.

        :returns: the rate as a percentage (may be negative), or ``None`` when
                  there was no income to divide by.
        """
        income = float(InsightsService._month_income(user_id, year, month))
        expense = float(InsightsService._month_expense(user_id, year, month))
        if income <= 0:
            return None
        return (income - expense) / income * 100

    @staticmethod
    def month_on_month(user_id: int, year: int, month: int) -> dict:
        """
        Compare this month's expense with the previous month's.

        :returns: a dict with the previous total, the percentage change, and
                  a direction flag ('up' | 'down' | 'flat').
        """
        prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
        this_expense = float(InsightsService._month_expense(user_id, year, month))
        prev_expense = float(InsightsService._month_expense(user_id, prev_year, prev_month))

        if prev_expense == 0:
            change = None
        else:
            change = (this_expense - prev_expense) / prev_expense * 100

        direction = 'flat'
        if change is not None:
            if change > 1:
                direction = 'up'
            elif change < -1:
                direction = 'down'

        return {'prev_expense': prev_expense,
                'this_expense': this_expense,
                'change_pct': change,
                'direction': direction}

    # ------------------------------------------------------------------ #
    # Trend + alerts
    # ------------------------------------------------------------------ #
    @staticmethod
    def spending_trend(user_id: int, months: int = 6) -> list[dict]:
        """
        Income / expense / net for each of the last ``months`` months,
        oldest first — used to draw the dashboard trend chart.
        """
        today = datetime.date.today()
        trend: list[dict] = []
        year, month = today.year, today.month

        # Walk backwards, then reverse so the list reads oldest → newest
        points = []
        for _ in range(months):
            income = float(InsightsService._month_income(user_id, year, month))
            expense = float(InsightsService._month_expense(user_id, year, month))
            points.append({
                'label': datetime.date(year, month, 1).strftime('%b'),
                'income': income,
                'expense': expense,
                'net': income - expense,
            })
            year, month = (year - 1, 12) if month == 1 else (year, month - 1)

        trend = list(reversed(points))
        return trend

    @staticmethod
    def overspending_alerts(user_id: int, year: int, month: int) -> list[str]:
        """
        Build a list of plain-language alerts for the dashboard.

        Combines three signals: per-category budget overruns, a sharp
        month-on-month rise in spending, and a negative savings rate.
        """
        alerts: list[str] = []

        # 1) Budget overruns
        budgeted = (Category.query
                    .filter_by(user_id=user_id, archived=False)
                    .filter(Category.monthly_budget.isnot(None))
                    .all())
        for cat in budgeted:
            spent = (Transaction.query
                     .filter(Transaction.user_id == user_id,
                             Transaction.category_id == cat.category_id,
                             Transaction.type == 'expense',
                             extract('year', Transaction.date) == year,
                             extract('month', Transaction.date) == month)
                     .with_entities(func.sum(Transaction.amount))
                     .scalar() or Decimal('0'))
            if spent > cat.monthly_budget:
                over = float(spent - cat.monthly_budget)
                alerts.append(f'Over budget on {cat.name} by £{over:,.2f}.')

        # 2) Month-on-month spike
        mom = InsightsService.month_on_month(user_id, year, month)
        if mom['change_pct'] is not None and mom['change_pct'] > 20:
            alerts.append(
                f'Spending is up {mom["change_pct"]:.0f}% compared with last month.')

        # 3) Negative savings rate
        rate = InsightsService.savings_rate(user_id, year, month)
        if rate is not None and rate < 0:
            alerts.append('You spent more than you earned this month.')

        return alerts

    # ------------------------------------------------------------------ #
    # Aggregate
    # ------------------------------------------------------------------ #
    @staticmethod
    def dashboard_insights(user_id: int, year: int, month: int) -> dict:
        """
        Convenience aggregate used by the dashboard route — runs all the
        individual calculations and returns them in one dict so the route
        stays thin.
        """
        return {
            'highest_category': InsightsService.highest_spending_category(user_id, year, month),
            'avg_daily_spend':  InsightsService.average_daily_spend(user_id, year, month),
            'savings_rate':     InsightsService.savings_rate(user_id, year, month),
            'mom':              InsightsService.month_on_month(user_id, year, month),
            'alerts':           InsightsService.overspending_alerts(user_id, year, month),
        }
