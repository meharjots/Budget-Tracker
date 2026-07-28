from flask_wtf import FlaskForm
from wtforms import PasswordField, BooleanField, SubmitField
from wtforms.validators import DataRequired


class DeleteAccountForm(FlaskForm):
    """
    Confirmation form for permanent account deletion.

    Two barriers guard against accidental deletion:
      * the user must re-enter their password, and
      * they must tick an explicit "I understand" checkbox.
    The CSRF token (added automatically by FlaskForm) prevents a forged
    cross-site request from triggering a deletion.
    """
    password = PasswordField('Confirm your password',
                             validators=[DataRequired()])
    confirm = BooleanField(
        'I understand this permanently deletes my account and all my data.',
        validators=[DataRequired(message='Please tick the box to confirm.')])
    submit = SubmitField('Delete my account')
