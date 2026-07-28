import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from sqlalchemy import or_
from app import db
from app.models import Transaction, Category
from app.transactions.forms import TransactionForm
from app.helpers import active_category_choices, get_owned_or_404, parse_iso_date
from app.logging_config import audit_log

transactions = Blueprint('transactions', __name__, url_prefix='/transactions')


@transactions.route('/')
@login_required
def index():
    """
    List the current user's transactions, with optional search and filters.

    Query parameters (all optional, read from the URL):
        q        → free-text search; matches the note OR the category name
        type     → 'income', 'expense', or '' (all)
        category → a category_id to filter by, or '' (all)

    The query is built up STEP BY STEP.  We start with the base query
    (this user's transactions) and conditionally chain extra .filter()
    calls only when a parameter was supplied.  SQLAlchemy doesn't touch
    the database until we call .all() at the end, so chaining filters is
    efficient — it all becomes one single SQL statement.
    """
    # Read the search/filter values from the URL query string.
    # .strip() removes accidental leading/trailing spaces from the search box.
    search   = request.args.get('q', '').strip()
    type_f   = request.args.get('type', '').strip()
    cat_f    = request.args.get('category', '').strip()
    date_from = request.args.get('from', '').strip()
    date_to   = request.args.get('to', '').strip()

    # Sorting parameters:
    #   sort  → which column to order by ('date' or 'amount')
    #   order → 'asc' (ascending) or 'desc' (descending)
    sort  = request.args.get('sort', 'date')
    order = request.args.get('order', 'desc')

    # Base query: only ever this user's own transactions (security).
    # We outer-join Category so we can also search on the category name,
    # while still including transactions whose category is NULL.
    query = (Transaction.query
             .outerjoin(Category, Transaction.category_id == Category.category_id)
             .filter(Transaction.user_id == current_user.user_id))

    # ── Free-text search ──────────────────────────────────────────────
    if search:
        # ilike = case-insensitive LIKE.  The % wildcards mean "contains".
        # or_() matches if EITHER the note OR the category name contains
        # the search term, e.g. searching "rent" finds both a note that
        # says "rent paid" and any transaction in the "Rent" category.
        pattern = f'%{search}%'
        query = query.filter(or_(Transaction.note.ilike(pattern),
                                 Category.name.ilike(pattern)))

    # ── Type filter (income / expense) ────────────────────────────────
    if type_f in ('income', 'expense'):
        query = query.filter(Transaction.type == type_f)

    # ── Category filter ───────────────────────────────────────────────
    # We guard with .isdigit() so a malformed value can't crash int().
    if cat_f.isdigit():
        query = query.filter(Transaction.category_id == int(cat_f))

    # ── Date-range filter ─────────────────────────────────────────────
    # The <input type="date"> sends an ISO string like '2025-06-01'.
    # We parse it inside a try/except so a malformed date can't crash the
    # page — if parsing fails we simply ignore that bound.
    start = parse_iso_date(date_from)
    if start:
        query = query.filter(Transaction.date >= start)
    elif date_from:
        date_from = ''        # blank out an invalid value so the form resets

    end = parse_iso_date(date_to)
    if end:
        query = query.filter(Transaction.date <= end)
    elif date_to:
        date_to = ''

    # ── Sorting ───────────────────────────────────────────────────────
    # We map the user-supplied 'sort' string to a real column.  This is a
    # whitelist: only 'date' and 'amount' are allowed, so a user cannot
    # inject an arbitrary column name through the URL.
    sort_columns = {'date': Transaction.date, 'amount': Transaction.amount}
    sort_col = sort_columns.get(sort, Transaction.date)   # default to date
    # .desc() or .asc() sets the SQL ORDER BY direction.
    sort_col = sort_col.desc() if order == 'desc' else sort_col.asc()

    # ── Pagination ────────────────────────────────────────────────────
    # Read the requested page number from the URL (?page=2).  type=int makes
    # Flask convert it for us and default to 1 if it's missing or invalid.
    page = request.args.get('page', 1, type=int)

    # .paginate() runs the query but fetches only ONE page of rows using
    # SQL's LIMIT and OFFSET, instead of loading every transaction into
    # memory.  For page 2 with per_page=10 it runs "... LIMIT 10 OFFSET 10".
    #   error_out=False → an out-of-range page returns an empty list rather
    #                     than raising a 404 error.
    pagination = (query
                  .order_by(sort_col)
                  .paginate(page=page, per_page=10, error_out=False))

    return render_template('transactions/index.html',
                           pagination=pagination,
                           categories=active_category_choices(current_user.user_id),
                           # echo the current filter values back so the form
                           # stays populated after submitting
                           search=search,
                           type_f=type_f,
                           cat_f=cat_f,
                           date_from=date_from,
                           date_to=date_to,
                           sort=sort,
                           order=order)


@transactions.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    """
    GET  → blank form with today's date pre-filled.
    POST → validate; on success, write to DB and redirect to the list.
    """
    form = TransactionForm()
    form.category.choices = active_category_choices(current_user.user_id)

    if form.validate_on_submit():
        txn = Transaction(
            user_id     = current_user.user_id,
            category_id = form.category.data,
            date        = form.date.data,
            amount      = form.amount.data,
            type        = form.type.data,
            note        = form.note.data,
        )
        db.session.add(txn)
        db.session.commit()
        audit_log(f'transaction create id={txn.transaction_id} user={current_user.user_id}')
        flash('Transaction added successfully.', 'success')
        return redirect(url_for('transactions.index'))

    if request.method == 'GET':
        form.date.data = datetime.date.today()   # sensible default

    return render_template('transactions/form.html', form=form,
                           title='Add Transaction')


@transactions.route('/edit/<int:txn_id>', methods=['GET', 'POST'])
@login_required
def edit(txn_id):
    """
    first_or_404() ensures the transaction exists AND belongs to this user.
    Without the user_id filter, any logged-in user could edit anyone else's
    transaction by changing the URL — this is an Insecure Direct Object
    Reference (IDOR) vulnerability.
    """
    txn = get_owned_or_404(Transaction, transaction_id=txn_id)

    form = TransactionForm(obj=txn)   # pre-fill all fields from the model
    form.category.choices = active_category_choices(current_user.user_id)

    if form.validate_on_submit():
        txn.date        = form.date.data
        txn.type        = form.type.data
        txn.amount      = form.amount.data
        txn.category_id = form.category.data
        txn.note        = form.note.data
        db.session.commit()
        audit_log(f'transaction edit id={txn.transaction_id} user={current_user.user_id}')
        flash('Transaction updated.', 'success')
        return redirect(url_for('transactions.index'))

    return render_template('transactions/form.html', form=form,
                           title='Edit Transaction')


@transactions.route('/delete/<int:txn_id>', methods=['POST'])
@login_required
def delete(txn_id):
    """
    Delete uses POST, not GET.  A GET-based delete would be unsafe:
    a browser pre-fetching links or a CSRF attack could trigger deletions.
    The form in the template includes a CSRF token to prevent cross-site
    request forgery.
    """
    txn = get_owned_or_404(Transaction, transaction_id=txn_id)
    db.session.delete(txn)
    db.session.commit()
    audit_log(f'transaction delete id={txn_id} user={current_user.user_id}')
    flash('Transaction deleted.', 'info')
    return redirect(url_for('transactions.index'))
