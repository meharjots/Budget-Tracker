"""
Account blueprint — the user's own account management: a GDPR data export
and secure, password-confirmed account deletion.
"""
import json

from flask import (Blueprint, render_template, redirect, url_for, flash,
                   make_response)
from flask_login import login_required, logout_user, current_user

from app import bcrypt
from app.account.forms import DeleteAccountForm
from app.account.service import AccountService
from app.logging_config import audit_log

account = Blueprint('account', __name__, url_prefix='/account')


@account.route('/')
@login_required
def index():
    """Account page: data export and the account-deletion danger zone."""
    form = DeleteAccountForm()
    return render_template('account/index.html', form=form)


@account.route('/export')
@login_required
def export_data():
    """
    Download a complete JSON copy of the user's data (GDPR portability).

    Serving it as an attachment prompts a file download rather than showing
    the JSON in the browser.
    """
    data = AccountService.export_user_data(current_user.user_id)
    payload = json.dumps(data, indent=2)

    audit_log(f'data export user={current_user.user_id}')

    response = make_response(payload)
    response.headers['Content-Disposition'] = (
        'attachment; filename=my-budget-data.json')
    response.headers['Content-Type'] = 'application/json'
    return response


@account.route('/delete', methods=['POST'])
@login_required
def delete():
    """
    Permanently delete the account after verifying the password.

    Flow:
      1. Validate the form (CSRF token, password present, checkbox ticked).
      2. Re-check the password with bcrypt — a logged-in session alone is not
         enough authority for an irreversible action.
      3. Delete all data via AccountService (transactional, with rollback).
      4. Log the user out and send them to the registration page.
    """
    form = DeleteAccountForm()

    if not form.validate_on_submit():
        for field_errors in form.errors.values():
            for msg in field_errors:
                flash(msg, 'danger')
        return redirect(url_for('account.index'))

    # Re-authenticate: the password must match before we destroy anything
    if not bcrypt.check_password_hash(current_user.password_hash,
                                      form.password.data):
        audit_log(f'account delete denied (bad password) '
                  f'user={current_user.user_id}')
        flash('Incorrect password — account not deleted.', 'danger')
        return redirect(url_for('account.index'))

    user_id = current_user.user_id
    try:
        AccountService.delete_user_account(user_id)
    except Exception:
        flash('Something went wrong and your account was not deleted. '
              'Please try again.', 'danger')
        return redirect(url_for('account.index'))

    audit_log(f'account deleted user={user_id}')
    logout_user()
    flash('Your account and all associated data have been permanently '
          'deleted.', 'info')
    return redirect(url_for('auth.register'))
