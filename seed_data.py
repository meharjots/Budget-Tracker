"""
seed_data.py — Run ONCE to populate the database with realistic demo data.

Usage:
    python seed_data.py

Creates a demo user (demo@budget.com / Demo1234!) and populates the LAST
FOUR MONTHS (relative to today) with transactions across varied categories.
Anchoring to today means the dashboard is already populated when you open it,
which is ideal for the AT3 demo recording.
"""
import datetime
from decimal import Decimal
from dateutil.relativedelta import relativedelta  # falls back below if missing

from app import create_app, db
from app.models import User, Category, Transaction
from flask_bcrypt import Bcrypt

app = create_app()
bcrypt = Bcrypt(app)

CATEGORIES = [
    ('Salary',        'income'),
    ('Freelance',     'income'),
    ('Rent',          'expense'),
    ('Groceries',     'expense'),
    ('Transport',     'expense'),
    ('Utilities',     'expense'),
    ('Eating Out',    'expense'),
    ('Entertainment', 'expense'),
    ('Clothing',      'expense'),
    ('Health',        'expense'),
]

# A repeating monthly pattern: (day, category, type, amount, note)
# This pattern is applied to each of the last four months.
MONTHLY_PATTERN = [
    ( 1, 'Salary',        'income',  1800.00, 'Monthly salary'),
    ( 1, 'Rent',          'expense',  750.00, 'Monthly rent'),
    ( 4, 'Groceries',     'expense',   58.40, 'Weekly shop'),
    ( 7, 'Transport',     'expense',   55.00, 'Monthly bus pass'),
    (10, 'Eating Out',    'expense',   21.50, 'Meal out'),
    (12, 'Entertainment', 'expense',   14.99, 'Streaming subscription'),
    (14, 'Groceries',     'expense',   47.20, 'Weekly shop'),
    (16, 'Utilities',     'expense',   82.00, 'Gas and electricity'),
    (18, 'Health',        'expense',   35.00, 'Gym membership'),
    (22, 'Groceries',     'expense',   54.30, 'Weekly shop'),
    (25, 'Clothing',      'expense',   45.00, 'New clothes'),
    (27, 'Freelance',     'income',   320.00, 'Side project'),
]


def month_start(d):
    """Return the first day of the month for a given date."""
    return d.replace(day=1)


def shift_months(d, n):
    """Go back n months from date d, returning the first of that month."""
    try:
        return month_start(d) - relativedelta(months=n)
    except NameError:
        # Fallback if python-dateutil isn't installed: manual month maths
        y, m = d.year, d.month - n
        while m < 1:
            m += 12
            y -= 1
        return datetime.date(y, m, 1)


with app.app_context():
    # Clear existing data so re-running doesn't create duplicates
    Transaction.query.delete()
    Category.query.delete()
    User.query.delete()
    db.session.commit()

    # Create demo user
    hashed = bcrypt.generate_password_hash('Demo1234!').decode('utf-8')
    user = User(name='Meharjot', email='demo@budget.com', password_hash=hashed)
    db.session.add(user)
    db.session.commit()

    # Create categories.  A few carry monthly budgets, deliberately tuned so
    # the dashboard demonstrates all three budget states with the current
    # month's seeded spend: Groceries ~64% (green), Eating Out ~86% (amber),
    # Transport ~110% (over).  Adjust freely — this only affects demo data.
    BUDGETS = {'Groceries': 250, 'Eating Out': 25, 'Transport': 50}
    cat_map = {}
    for name, cat_type in CATEGORIES:
        cat = Category(user_id=user.user_id, name=name, type=cat_type)
        if name in BUDGETS:
            cat.monthly_budget = Decimal(str(BUDGETS[name]))
        db.session.add(cat)
        db.session.commit()
        cat_map[name] = cat.category_id

    # Seed the last 4 months, including the current one (offsets 3,2,1,0)
    today = datetime.date.today()
    count = 0
    for offset in (3, 2, 1, 0):
        base = shift_months(today, offset)   # first day of that month
        for day, cat_name, txn_type, amount, note in MONTHLY_PATTERN:
            # For the CURRENT month (offset 0), skip the day-1 Rent and Salary.
            # These are covered by recurring templates, so you can demo the
            # "Generate this month" button creating them live in the video.
            if offset == 0 and day == 1 and cat_name in ('Rent', 'Salary'):
                continue
            # Don't create future-dated transactions in the current month
            txn_date = base.replace(day=day)
            if txn_date > today:
                continue
            db.session.add(Transaction(
                user_id     = user.user_id,
                category_id = cat_map[cat_name],
                date        = txn_date,
                amount      = Decimal(str(amount)),
                type        = txn_type,
                note        = note,
            ))
            count += 1

    db.session.commit()

    # Add a couple of recurring templates to demonstrate FR-08
    from app.models import RecurringTemplate
    db.session.add_all([
        RecurringTemplate(user_id=user.user_id, category_id=cat_map['Rent'],
                          day_of_month=1, amount=Decimal('750.00'),
                          type='expense', note='Monthly rent', active=True),
        RecurringTemplate(user_id=user.user_id, category_id=cat_map['Salary'],
                          day_of_month=1, amount=Decimal('1800.00'),
                          type='income', note='Monthly salary', active=True),
    ])
    db.session.commit()

    print(f'✓ Demo data loaded. Log in with: demo@budget.com / Demo1234!')
    print(f'  {count} transactions across {len(CATEGORIES)} categories,')
    print(f'  spanning the last 4 months up to {today.isoformat()}.')
