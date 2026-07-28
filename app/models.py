from datetime import datetime, timezone
from app import db, login_manager
from flask_login import UserMixin


# ---------------------------------------------------------------------------
# Flask-Login requires this function.  Whenever a request arrives and there
# is a user_id stored in the session cookie, Flask-Login calls load_user()
# to rebuild the User object.  Without it, @login_required would always fail.
# ---------------------------------------------------------------------------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class User(db.Model, UserMixin):
    """
    One row per registered user.

    UserMixin adds four properties Flask-Login needs:
      is_authenticated, is_active, is_anonymous, get_id()
    We override get_id() so it returns our primary key column name.

    password_hash stores the bcrypt output (always 60 characters).
    The plaintext password is NEVER stored — only the hash.
    """
    __tablename__ = 'user'

    user_id       = db.Column(db.Integer, primary_key=True)
    name          = db.Column(db.String(60), nullable=False, default='')
    email         = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(60), nullable=False)
    created_at    = db.Column(db.DateTime,
                              default=lambda: datetime.now(timezone.utc))

    # ── Brute-force protection ────────────────────────────────────────
    # failed_logins counts consecutive bad attempts; locked_until holds the
    # UTC time the account is locked until (NULL = not locked).  Both are
    # reset on a successful login.
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until  = db.Column(db.DateTime, nullable=True)

    # Relationships: accessing user.categories gives a query object;
    # lazy='dynamic' means the database is only hit when you call .all() etc.
    categories   = db.relationship('Category',   backref='owner', lazy='dynamic')
    transactions = db.relationship('Transaction', backref='owner', lazy='dynamic')

    def get_id(self):
        """Flask-Login expects get_id() to return a unicode string."""
        return str(self.user_id)

    @property
    def display_name(self):
        """
        Returns the user's name for greetings.  If no name was supplied,
        falls back to the part of the email before the '@'.
        """
        return self.name or self.email.split('@')[0]

    def is_locked(self) -> bool:
        """True if the account is currently within its lockout window."""
        if self.locked_until is None:
            return False
        # SQLite returns naive datetimes, so compare against naive UTC.
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return self.locked_until > now


class Category(db.Model):
    """
    User-defined spending / income label (e.g. "Rent", "Salary").

    archived=True hides the category from entry forms but preserves all
    historical transaction records — so past totals remain correct.
    """
    __tablename__ = 'category'

    category_id = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('user.user_id'),
                            nullable=False, index=True)
    name        = db.Column(db.String(50), nullable=False)
    type        = db.Column(db.String(10), nullable=False,
                            default='expense')   # 'income' | 'expense'
    archived    = db.Column(db.Boolean, default=False)
    # Optional monthly spending limit.  NULL means "no budget set".
    # When set, the dashboard warns if the month's spending exceeds it.
    monthly_budget = db.Column(db.Numeric(10, 2), nullable=True)

    transactions = db.relationship('Transaction', backref='category',
                                   lazy='dynamic')


class Transaction(db.Model):
    """
    Core financial record — one row per income or expense event.

    IMPORTANT: amount uses Numeric(10, 2) NOT Float.
    IEEE-754 floating-point arithmetic introduces tiny rounding errors
    (e.g. 0.1 + 0.2 = 0.30000000000000004) that are unacceptable in
    financial software.  DECIMAL/NUMERIC stores exact values.

    The composite index on (user_id, date) speeds up monthly-summary
    queries, which filter on both columns simultaneously (NFR-02).
    """
    __tablename__ = 'transaction'

    transaction_id = db.Column(db.Integer, primary_key=True)
    user_id        = db.Column(db.Integer,
                               db.ForeignKey('user.user_id'), nullable=False)
    category_id    = db.Column(db.Integer,
                               db.ForeignKey('category.category_id'),
                               nullable=True)
    # If this transaction was generated from a recurring template, this links
    # back to it.  NULL for normal, manually-entered transactions.  We use it
    # to avoid generating the same recurring transaction twice in one month.
    template_id    = db.Column(db.Integer,
                               db.ForeignKey('recurring_template.template_id'),
                               nullable=True)
    date           = db.Column(db.Date, nullable=False)
    amount         = db.Column(db.Numeric(10, 2), nullable=False)
    type           = db.Column(db.String(10), nullable=False)  # 'income'|'expense'
    note           = db.Column(db.String(255), default='')

    __table_args__ = (
        db.Index('ix_transaction_user_date', 'user_id', 'date'),
    )


class RecurringTemplate(db.Model):
    """
    A reusable monthly template (FR-08), e.g. "Rent, £750, expense, day 1".

    Rather than running a background scheduler (a cron job), the user clicks
    "Generate" on the recurring page and the app creates this month's
    transactions from all active templates.  This is a deliberate design
    choice: it keeps the demo simple and avoids the complexity and fragility
    of a always-running scheduler, while still demonstrating the concept.

    day_of_month is clamped to 1–28 so it is always valid in every month
    (February only has 28 days).
    """
    __tablename__ = 'recurring_template'

    template_id  = db.Column(db.Integer, primary_key=True)
    user_id      = db.Column(db.Integer, db.ForeignKey('user.user_id'),
                             nullable=False)
    category_id  = db.Column(db.Integer, db.ForeignKey('category.category_id'),
                             nullable=True)
    day_of_month = db.Column(db.Integer, nullable=False, default=1)
    amount       = db.Column(db.Numeric(10, 2), nullable=False)
    type         = db.Column(db.String(10), nullable=False)   # 'income'|'expense'
    note         = db.Column(db.String(255), default='')
    active       = db.Column(db.Boolean, default=True)

    category = db.relationship('Category')
    # When a template is generated, the resulting transactions point back here.
    generated = db.relationship('Transaction', backref='template', lazy='dynamic')
