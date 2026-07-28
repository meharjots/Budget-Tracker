import datetime
from decimal import Decimal
from sqlalchemy import func, extract
from app import db
from app.models import Transaction, Category


class ReportService:
    """
    All data-aggregation logic lives here, separated from the HTTP layer.

    Benefits for the code walkthrough:
      1. The route stays thin — it only handles HTTP concerns.
      2. These methods can be unit-tested directly, without an HTTP client.
      3. If we later switch from SQLite to MySQL, only this file changes.

    This is the Service layer in our MVC architecture.
    """

    @staticmethod
    def get_monthly_summary(user_id: int, year: int, month: int) -> dict:
        """
        Returns a dict with income total, expense total, net balance, and a
        per-category breakdown of expenses for the requested month.

        SQLAlchemy's extract() translates to strftime('%Y', ...) on SQLite
        and to EXTRACT(YEAR FROM ...) on MySQL/PostgreSQL — so the same
        Python code works on both databases.
        """
        def _base():
            """Shared filter applied to both income and expense queries."""
            return (Transaction.query
                    .filter(Transaction.user_id == user_id)
                    .filter(extract('year',  Transaction.date) == year)
                    .filter(extract('month', Transaction.date) == month))

        total_income = (_base()
                        .filter(Transaction.type == 'income')
                        .with_entities(func.sum(Transaction.amount))
                        .scalar() or Decimal('0'))

        total_expense = (_base()
                         .filter(Transaction.type == 'expense')
                         .with_entities(func.sum(Transaction.amount))
                         .scalar() or Decimal('0'))

        # Per-category breakdown for the pie chart
        # We JOIN Transaction → Category so we can get the category name
        by_category = (
            db.session.query(
                Category.name,
                func.sum(Transaction.amount).label('total')
            )
            .join(Transaction,
                  Transaction.category_id == Category.category_id)
            .filter(Transaction.user_id == user_id)
            .filter(extract('year',  Transaction.date) == year)
            .filter(extract('month', Transaction.date) == month)
            .filter(Transaction.type == 'expense')
            .group_by(Category.name)
            .all()
        )

        return {
            'income':      float(total_income),
            'expense':     float(total_expense),
            'net':         float(total_income - total_expense),
            'by_category': [{'name': r.name, 'total': float(r.total)}
                            for r in by_category],
        }

    @staticmethod
    def get_savings_to_date(user_id: int, year: int, month: int) -> dict:
        """
        Calculate the user's cumulative savings (running balance) up to and
        including the END of the selected month.

        The maths:
            savings = (sum of ALL income on or before month-end)
                    - (sum of ALL expenses on or before month-end)

        A POSITIVE result means the user has saved overall (in the black).
        A NEGATIVE result means they have spent more than they earned to
        date (in the red).

        We work out the first day of the NEXT month and filter for any
        transaction strictly before it — this neatly includes every day of
        the selected month regardless of how many days it has (28/30/31).
        """
        # First day of the month AFTER the selected one
        if month == 12:
            next_month_start = datetime.date(year + 1, 1, 1)
        else:
            next_month_start = datetime.date(year, month + 1, 1)

        total_income = (
            Transaction.query
            .filter(Transaction.user_id == user_id)
            .filter(Transaction.type == 'income')
            .filter(Transaction.date < next_month_start)
            .with_entities(func.sum(Transaction.amount))
            .scalar() or Decimal('0')
        )

        total_expense = (
            Transaction.query
            .filter(Transaction.user_id == user_id)
            .filter(Transaction.type == 'expense')
            .filter(Transaction.date < next_month_start)
            .with_entities(func.sum(Transaction.amount))
            .scalar() or Decimal('0')
        )

        savings = total_income - total_expense
        return {
            'savings':    float(savings),
            'is_positive': savings >= 0,   # drives green/red styling on the card
        }

    @staticmethod
    def get_budget_status(user_id: int, year: int, month: int) -> list:
        """
        For each category that has a monthly_budget set, compare that budget
        against the actual amount spent in the selected month.

        Returns a list of dicts, one per budgeted category, e.g.:
            {'name': 'Eating Out', 'budget': 100.0, 'spent': 130.0,
             'over': True, 'percent': 130}

        The dashboard uses 'over' to show a red warning and 'percent' to
        size a progress bar.
        """
        # All non-archived categories for this user that have a budget set
        budgeted = (Category.query
                    .filter_by(user_id=user_id, archived=False)
                    .filter(Category.monthly_budget.isnot(None))
                    .all())

        results = []
        for cat in budgeted:
            spent = (Transaction.query
                     .filter(Transaction.user_id == user_id)
                     .filter(Transaction.category_id == cat.category_id)
                     .filter(Transaction.type == 'expense')
                     .filter(extract('year',  Transaction.date) == year)
                     .filter(extract('month', Transaction.date) == month)
                     .with_entities(func.sum(Transaction.amount))
                     .scalar() or Decimal('0'))

            budget = cat.monthly_budget
            # Guard against divide-by-zero if a budget of 0 was somehow set
            percent = int((spent / budget) * 100) if budget and budget > 0 else 0

            results.append({
                'name':    cat.name,
                'budget':  float(budget),
                'spent':   float(spent),
                'over':    spent > budget,
                'percent': min(percent, 100),   # cap the bar at 100% width
                'raw_percent': percent,          # the true % for the label
            })
        return results

    @staticmethod
    def get_monthly_totals(user_id: int, year: int) -> list:
        """
        Returns a 12-element list — one dict per month — with income and
        expense totals.  Months with no transactions have 0.0 values.
        Used to populate the bar chart on the dashboard.
        """
        rows = (
            db.session.query(
                extract('month', Transaction.date).label('month'),
                Transaction.type,
                func.sum(Transaction.amount).label('total')
            )
            .filter(Transaction.user_id == user_id)
            .filter(extract('year', Transaction.date) == year)
            .group_by('month', Transaction.type)
            .all()
        )

        # Build a 12-slot list initialised to zero
        monthly = [{'month': m, 'income': 0.0, 'expense': 0.0}
                   for m in range(1, 13)]

        for row in rows:
            idx = int(row.month) - 1          # month 1 → index 0
            monthly[idx][row.type] = float(row.total)

        return monthly
