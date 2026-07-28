import datetime
from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from app import db
from app.models import RecurringTemplate, Transaction, Category
from app.recurring.forms import RecurringForm
from app.helpers import active_category_choices, get_owned_or_404
from app.logging_config import audit_log

recurring = Blueprint('recurring', __name__, url_prefix='/recurring')


@recurring.route('/')
@login_required
def index():
    """List all recurring templates for the current user."""
    templates = (RecurringTemplate.query
                 .filter_by(user_id=current_user.user_id)
                 .order_by(RecurringTemplate.day_of_month)
                 .all())
    return render_template('recurring/index.html', templates=templates)


@recurring.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    form = RecurringForm()
    form.category.choices = active_category_choices(current_user.user_id)

    if form.validate_on_submit():
        tmpl = RecurringTemplate(
            user_id      = current_user.user_id,
            category_id  = form.category.data,
            type         = form.type.data,
            amount       = form.amount.data,
            day_of_month = form.day_of_month.data,
            note         = form.note.data,
            active       = True,
        )
        db.session.add(tmpl)
        db.session.commit()
        flash('Recurring template saved.', 'success')
        return redirect(url_for('recurring.index'))

    return render_template('recurring/form.html', form=form)


@recurring.route('/toggle/<int:template_id>', methods=['POST'])
@login_required
def toggle(template_id):
    """Pause or resume a template without deleting it."""
    tmpl = get_owned_or_404(RecurringTemplate, template_id=template_id)
    tmpl.active = not tmpl.active
    db.session.commit()
    flash('Template ' + ('resumed.' if tmpl.active else 'paused.'), 'info')
    return redirect(url_for('recurring.index'))


@recurring.route('/delete/<int:template_id>', methods=['POST'])
@login_required
def delete(template_id):
    tmpl = get_owned_or_404(RecurringTemplate, template_id=template_id)
    db.session.delete(tmpl)
    db.session.commit()
    flash('Template deleted.', 'info')
    return redirect(url_for('recurring.index'))


@recurring.route('/generate', methods=['POST'])
@login_required
def generate():
    """
    Generate THIS MONTH's transactions from all active templates.

    For each active template we check whether a transaction has ALREADY been
    generated from it this month (by matching template_id + year + month).
    If not, we create one dated on the template's day_of_month.  This makes
    the operation IDEMPOTENT — clicking "Generate" twice in the same month
    won't create duplicates.
    """
    today = datetime.date.today()
    templates = (RecurringTemplate.query
                 .filter_by(user_id=current_user.user_id, active=True)
                 .all())

    created = 0
    for tmpl in templates:
        # Has this template already produced a transaction this month?
        already = (Transaction.query
                   .filter(Transaction.template_id == tmpl.template_id)
                   .filter(db.extract('year',  Transaction.date) == today.year)
                   .filter(db.extract('month', Transaction.date) == today.month)
                   .first())
        if already:
            continue   # skip — don't duplicate

        txn = Transaction(
            user_id     = current_user.user_id,
            category_id = tmpl.category_id,
            template_id = tmpl.template_id,
            date        = today.replace(day=tmpl.day_of_month),
            amount      = tmpl.amount,
            type        = tmpl.type,
            note        = tmpl.note or 'Recurring',
        )
        db.session.add(txn)
        created += 1

    db.session.commit()
    audit_log(f'recurring generate count={created} user={current_user.user_id}')
    if created:
        flash(f'Generated {created} recurring transaction(s) for this month.', 'success')
    else:
        flash('All recurring transactions for this month already exist.', 'info')
    return redirect(url_for('recurring.index'))
