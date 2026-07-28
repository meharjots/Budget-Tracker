"""
ImportService — parses, validates, and imports a transactions CSV.

The import is a two-phase "wizard":
  * ``parse_and_validate`` inspects the file and reports what WOULD happen
    (valid rows, errors, duplicates) without writing anything;
  * ``commit_import`` performs the actual insert inside a single database
    transaction, so either every valid row is imported or — on any failure —
    nothing is (rollback / all-or-nothing).

Keeping both phases here (not in the route) means the parsing and validation
rules can be unit-tested directly against strings, with no HTTP involved.
"""
from __future__ import annotations

import csv
import datetime
import io
from decimal import Decimal, InvalidOperation

from app import db
from app.models import Transaction, Category

# Accept the app's own export format and common UK variants
_DATE_FORMATS = ('%Y-%m-%d', '%d/%m/%Y')
MAX_ROWS = 2000            # guard against pathologically large uploads


def _clean_date(value: str):
    """
    Parse a date cell into a ``date``.

    Handles the app's CSV export quirk where dates are wrapped as
    ="2025-06-01" to stop Excel mangling them, then tries each accepted
    format.  Returns ``None`` if nothing parses.
    """
    v = (value or '').strip().strip('="')
    for fmt in _DATE_FORMATS:
        try:
            return datetime.datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    return None


class ImportService:
    """Two-phase CSV import for transactions."""

    @staticmethod
    def parse_and_validate(user_id: int, csv_text: str) -> dict:
        """
        Parse the CSV and classify every row without writing to the database.

        Each row is tagged ``valid``, ``error`` (with a message), or
        ``duplicate``.  A duplicate is a row whose date, type, amount, and
        note already exist for this user, OR that is repeated earlier in the
        same file.

        :returns: ``{'rows': [...], 'summary': {...}}`` where summary counts
                  total / valid / duplicates / errors.
        """
        rows: list[dict] = []
        seen_in_file: set = set()

        reader = csv.reader(io.StringIO(csv_text))
        raw_rows = list(reader)

        # Drop a header row if the first cell looks like a header
        if raw_rows and raw_rows[0] and raw_rows[0][0].strip().lower().lstrip('\ufeff') == 'date':
            raw_rows = raw_rows[1:]

        for i, cells in enumerate(raw_rows, start=1):
            if i > MAX_ROWS:
                rows.append({'row': i, 'status': 'error',
                             'error': f'File exceeds {MAX_ROWS}-row limit.'})
                break
            # Skip completely blank lines silently
            if not any(c.strip() for c in cells):
                continue

            # Pad short rows so indexing never raises
            cells = (cells + ['', '', '', '', ''])[:5]
            date_s, type_s, cat_s, amount_s, note_s = [c.strip() for c in cells]

            entry = {'row': i, 'date': date_s, 'type': type_s,
                     'category': cat_s, 'amount': amount_s, 'note': note_s}

            # ── Validate each field, collecting the first problem ──
            error = None
            parsed_date = _clean_date(date_s)
            t_type = type_s.lower()
            if parsed_date is None:
                error = f'Invalid date: "{date_s}"'
            elif t_type not in ('income', 'expense'):
                error = f'Type must be income or expense (got "{type_s}")'
            else:
                try:
                    amount = Decimal(amount_s.replace('£', '').replace(',', ''))
                    if amount <= 0:
                        error = 'Amount must be greater than zero'
                except (InvalidOperation, AttributeError):
                    error = f'Invalid amount: "{amount_s}"'

            if error:
                entry['status'] = 'error'
                entry['error'] = error
                rows.append(entry)
                continue

            # ── Duplicate detection (within file, then against the DB) ──
            key = (parsed_date.isoformat(), t_type, str(amount), note_s)
            is_dup_in_file = key in seen_in_file
            seen_in_file.add(key)

            db_dup = (Transaction.query
                      .filter_by(user_id=user_id, date=parsed_date,
                                 type=t_type, note=note_s)
                      .filter(Transaction.amount == amount)
                      .first())

            if is_dup_in_file or db_dup:
                entry['status'] = 'duplicate'
            else:
                entry['status'] = 'valid'
            rows.append(entry)

        summary = {
            'total':      len(rows),
            'valid':      sum(1 for r in rows if r['status'] == 'valid'),
            'duplicates': sum(1 for r in rows if r['status'] == 'duplicate'),
            'errors':     sum(1 for r in rows if r['status'] == 'error'),
        }
        return {'rows': rows, 'summary': summary}

    @staticmethod
    def commit_import(user_id: int, csv_text: str) -> dict:
        """
        Import every valid, non-duplicate row in ONE transaction.

        If any insert raises, the whole batch is rolled back and nothing is
        saved — the user's data can never be left half-imported.

        Missing categories named in the file are created on the fly (scoped
        to this user) so the import is self-contained.

        :returns: a result dict with counts and an optional error message.
        """
        analysis = ImportService.parse_and_validate(user_id, csv_text)

        # Cache of category-name → id, so we don't re-query per row
        cat_cache: dict[str, int] = {}

        def resolve_category(name: str, t_type: str):
            """Find (or create) a category by name for this user."""
            if not name:
                return None
            key = name.lower()
            if key in cat_cache:
                return cat_cache[key]
            cat = (Category.query
                   .filter(Category.user_id == user_id,
                           db.func.lower(Category.name) == key)
                   .first())
            if cat is None:
                cat = Category(user_id=user_id, name=name, type=t_type)
                db.session.add(cat)
                db.session.flush()          # assigns category_id
            cat_cache[key] = cat.category_id
            return cat.category_id

        imported = 0
        try:
            for r in analysis['rows']:
                if r['status'] != 'valid':
                    continue
                parsed_date = _clean_date(r['date'])
                t_type = r['type'].lower()
                amount = Decimal(r['amount'].replace('£', '').replace(',', ''))
                cat_id = resolve_category(r['category'], t_type)
                db.session.add(Transaction(
                    user_id=user_id, category_id=cat_id,
                    date=parsed_date, amount=amount,
                    type=t_type, note=r['note']))
                imported += 1
            db.session.commit()
        except Exception as exc:                  # noqa: BLE001 (report any error)
            db.session.rollback()
            return {'imported': 0, 'skipped_duplicates': 0,
                    'skipped_errors': 0, 'error': str(exc)}

        return {
            'imported': imported,
            'skipped_duplicates': analysis['summary']['duplicates'],
            'skipped_errors': analysis['summary']['errors'],
            'error': None,
        }
