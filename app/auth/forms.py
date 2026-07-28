import re
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Email, Length, EqualTo, ValidationError
from app.models import User


def validate_password_complexity(form, field):
    """
    Enforce a basic password policy (NCSC-aligned, beyond just length):
    at least one lowercase letter, one uppercase letter, and one digit.

    Raised as a WTForms ValidationError so the message shows next to the
    field, exactly like the built-in validators.
    """
    password = field.data or ''
    if not re.search(r'[a-z]', password):
        raise ValidationError('Include at least one lowercase letter.')
    if not re.search(r'[A-Z]', password):
        raise ValidationError('Include at least one uppercase letter.')
    if not re.search(r'[0-9]', password):
        raise ValidationError('Include at least one number.')


class RegistrationForm(FlaskForm):
    """
    FlaskForm automatically includes a hidden CSRF token field.
    When the browser submits the form, Flask-WTF validates the token
    before any of our custom validators run.

    validate_email() is a WTForms "inline validator": any method named
    validate_<fieldname> is called automatically as part of form.validate().
    """
    name     = StringField('Full Name',
                           validators=[DataRequired(),
                                       Length(max=60,
                                              message='Name must be 60 characters or fewer.')])
    email    = StringField('Email',    validators=[DataRequired(), Email()])
    password = PasswordField('Password',
                             validators=[DataRequired(),
                                         Length(min=8,
                                                message='Password must be at least 8 characters.'),
                                         validate_password_complexity])
    confirm  = PasswordField('Confirm Password',
                             validators=[DataRequired(),
                                         EqualTo('password',
                                                 message='Passwords must match.')])
    submit   = SubmitField('Create Account')

    def validate_email(self, email):
        """Reject duplicate email addresses with a clear, friendly message."""
        if User.query.filter_by(email=email.data).first():
            raise ValidationError(
                'That email is already registered — please log in instead.')


class LoginForm(FlaskForm):
    email    = StringField('Email',    validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit   = SubmitField('Log In')
