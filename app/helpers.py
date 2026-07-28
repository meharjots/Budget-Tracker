"""
Shared helper functions used across blueprints.

Centralising these removes duplication (the DRY principle): the
category-choice builder and the ownership-checked fetch were previously
repeated in several controllers.  Keeping one definition means a fix or
change happens in exactly one place.
"""
from __future__ import annotations

import datetime
from typing import Optional

from flask import abort
from flask_login import current_user

from app.models import Category


def active_category_choices(user_id: int) -> list[tuple[int, str]]:
    """
    Return ``(category_id, name)`` tuples for a user's non-archived
    categories, ordered alphabetically.

    Used to populate the ``SelectField`` choices on the transaction and
    recurring-template forms.

    :param user_id: the owner whose categories to list.
    :returns: a list of ``(id, name)`` tuples, possibly empty.
    """
    cats = (Category.query
            .filter_by(user_id=user_id, archived=False)
            .order_by(Category.name)
            .all())
    return [(c.category_id, c.name) for c in cats]


def get_owned_or_404(model, **filters):
    """
    Fetch a single row that MUST belong to the current user, or abort 404.

    This is the central guard against Insecure Direct Object References
    (IDOR): every lookup is scoped to ``current_user`` so one user can never
    read or modify another user's record by guessing an id in the URL.

    :param model: the SQLAlchemy model class to query.
    :param filters: column=value filters identifying the row (e.g. an id).
    :returns: the matching model instance.
    :raises: HTTP 404 if no matching row is owned by the current user.
    """
    filters['user_id'] = current_user.user_id
    obj = model.query.filter_by(**filters).first()
    if obj is None:
        abort(404)
    return obj


def parse_iso_date(value: str) -> Optional[datetime.date]:
    """
    Safely parse an ISO ``YYYY-MM-DD`` string into a ``date``.

    Returns ``None`` rather than raising if the string is empty or malformed,
    so callers can treat "no/!invalid date" uniformly without a try/except at
    every call site.

    :param value: the string to parse (may be empty).
    :returns: a ``date`` on success, otherwise ``None``.
    """
    if not value:
        return None
    try:
        return datetime.datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError:
        return None


def format_currency(amount) -> str:
    """
    Format a number as a GBP string, e.g. ``1234.5`` → ``"£1,234.50"``.

    :param amount: a number-like value (int, float, or Decimal).
    :returns: the formatted currency string.
    """
    return f'£{float(amount):,.2f}'
