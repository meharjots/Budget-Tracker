"""
AccountService — data-portability export and account deletion.

Both operations are kept in the service layer (not the route) so the HTTP
handler stays thin and the logic can be unit-tested directly.  Deletion is
performed inside a single database transaction with rollback, so a partial
failure can never leave a user half-deleted.
"""
from __future__ import annotations

import datetime

from app import db
from app.models import User, Category, Transaction, RecurringTemplate


class AccountService:
    """Operations that act on a whole user account."""

    @staticmethod
    def export_user_data(user_id: int) -> dict:
        """
        Assemble every record belonging to a user into a plain dictionary,
        ready to be serialised to JSON.

        This supports the GDPR right to data portability (Article 20): the
        user can download a complete, machine-readable copy of their data.

        :param user_id: the account to export.
        :returns: a nested dict of account, categories, transactions, and
                  recurring templates.
        """
        user = User.query.get(user_id)
        categories = Category.query.filter_by(user_id=user_id).all()
        transactions = (Transaction.query
                        .filter_by(user_id=user_id)
                        .order_by(Transaction.date)
                        .all())
        templates = RecurringTemplate.query.filter_by(user_id=user_id).all()

        return {
            'exported_at': datetime.datetime.now(
                datetime.timezone.utc).isoformat(),
            'account': {
                'name': user.name,
                'email': user.email,
                'created_at': user.created_at.isoformat() if user.created_at else None,
            },
            'categories': [
                {'name': c.name, 'type': c.type, 'archived': c.archived,
                 'monthly_budget': float(c.monthly_budget)
                 if c.monthly_budget is not None else None}
                for c in categories
            ],
            'transactions': [
                {'date': t.date.isoformat(), 'type': t.type,
                 'amount': float(t.amount),
                 'category': t.category.name if t.category else None,
                 'note': t.note or ''}
                for t in transactions
            ],
            'recurring_templates': [
                {'day_of_month': r.day_of_month, 'type': r.type,
                 'amount': float(r.amount),
                 'category': r.category.name if r.category else None,
                 'note': r.note or '', 'active': r.active}
                for r in templates
            ],
        }

    @staticmethod
    def delete_user_account(user_id: int) -> None:
        """
        Permanently delete a user and ALL of their data.

        Rows are removed in foreign-key-safe order — child records
        (transactions, then recurring templates, then categories) before the
        parent user — all inside one transaction.  If anything fails the
        whole operation is rolled back, so the account is never left in a
        partially-deleted state (recovery from partial failure).

        :param user_id: the account to delete.
        :raises: re-raises any database error after rolling back.
        """
        try:
            # Children first (they reference categories / the user)
            Transaction.query.filter_by(user_id=user_id).delete(
                synchronize_session=False)
            RecurringTemplate.query.filter_by(user_id=user_id).delete(
                synchronize_session=False)
            Category.query.filter_by(user_id=user_id).delete(
                synchronize_session=False)
            # Finally the parent user
            User.query.filter_by(user_id=user_id).delete(
                synchronize_session=False)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
