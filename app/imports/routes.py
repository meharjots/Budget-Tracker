"""
Imports blueprint — a three-step CSV import wizard:
  1. upload   →  choose a file
  2. preview  →  validate + classify rows, show a summary (nothing saved)
  3. confirm  →  import valid rows in one transaction (with rollback)

The parsed file content is carried from the preview step to the confirm step
in a hidden field, so the confirm step imports exactly what was previewed
without needing server-side session storage.
"""
from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user

from app.imports.forms import ImportUploadForm
from app.imports.service import ImportService
from app.logging_config import audit_log

# Blueprint named 'imports' — 'import' is a reserved Python keyword.
imports = Blueprint('imports', __name__, url_prefix='/import')


@imports.route('/', methods=['GET', 'POST'])
@login_required
def index():
    """Step 1 — upload a CSV, then show the validation preview."""
    form = ImportUploadForm()

    if form.validate_on_submit():
        # Read the uploaded bytes and decode as UTF-8 (ignoring a BOM)
        raw = form.file.data.read()
        try:
            csv_text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            flash('Could not read the file — please upload a UTF-8 CSV.',
                  'danger')
            return redirect(url_for('imports.index'))

        analysis = ImportService.parse_and_validate(current_user.user_id, csv_text)
        return render_template('imports/preview.html',
                               analysis=analysis, csv_text=csv_text)

    return render_template('imports/index.html', form=form)


@imports.route('/confirm', methods=['POST'])
@login_required
def confirm():
    """
    Step 3 — import the previewed rows.

    The hidden ``csv_text`` field is re-validated and imported by the service,
    which only writes valid, non-duplicate rows and rolls back on any error.
    """
    csv_text = request.form.get('csv_text', '')
    if not csv_text.strip():
        flash('Nothing to import.', 'warning')
        return redirect(url_for('imports.index'))

    result = ImportService.commit_import(current_user.user_id, csv_text)

    if result['error']:
        flash('Import failed and no rows were saved. Please check the file '
              'and try again.', 'danger')
        return redirect(url_for('imports.index'))

    audit_log(f'csv import imported={result["imported"]} '
              f'user={current_user.user_id}')
    flash(f'Imported {result["imported"]} transaction(s). '
          f'Skipped {result["skipped_duplicates"]} duplicate(s) and '
          f'{result["skipped_errors"]} invalid row(s).', 'success')
    return redirect(url_for('transactions.index'))
