from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from app import db
from app.models import Category
from app.categories.forms import CategoryForm

categories = Blueprint('categories', __name__, url_prefix='/categories')


@categories.route('/')
@login_required
def index():
    """Show all categories (active and archived) for this user."""
    cats = (Category.query
            .filter_by(user_id=current_user.user_id)
            .order_by(Category.archived, Category.name)   # active first
            .all())
    return render_template('categories/index.html', categories=cats)


@categories.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    form = CategoryForm()
    if form.validate_on_submit():
        cat = Category(
            user_id = current_user.user_id,
            name    = form.name.data,
            type    = form.type.data,
            monthly_budget = form.monthly_budget.data,   # may be None
        )
        db.session.add(cat)
        db.session.commit()
        flash(f'Category "{cat.name}" created.', 'success')
        return redirect(url_for('categories.index'))
    return render_template('categories/form.html', form=form, title='Add Category')


@categories.route('/edit/<int:cat_id>', methods=['GET', 'POST'])
@login_required
def edit(cat_id):
    cat = Category.query.filter_by(
        category_id=cat_id,
        user_id=current_user.user_id
    ).first_or_404()

    form = CategoryForm(obj=cat)
    if form.validate_on_submit():
        cat.name = form.name.data
        cat.type = form.type.data
        cat.monthly_budget = form.monthly_budget.data
        db.session.commit()
        flash(f'Category renamed to "{cat.name}".', 'success')
        return redirect(url_for('categories.index'))

    return render_template('categories/form.html', form=form, title='Edit Category')


@categories.route('/archive/<int:cat_id>', methods=['POST'])
@login_required
def archive(cat_id):
    """
    Toggle the archived flag.  We use POST (not GET) for the same reason
    as delete — idempotent state changes should not be triggered by GET.
    Archived categories are hidden from the transaction form but their
    associated transactions remain intact.
    """
    cat = Category.query.filter_by(
        category_id=cat_id,
        user_id=current_user.user_id
    ).first_or_404()

    cat.archived = not cat.archived
    db.session.commit()
    action = 'archived' if cat.archived else 'restored'
    flash(f'"{cat.name}" has been {action}.', 'info')
    return redirect(url_for('categories.index'))
