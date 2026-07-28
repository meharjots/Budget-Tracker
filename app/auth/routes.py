import datetime
from flask import (Blueprint, render_template, redirect, url_for, flash,
                   request, current_app)
from flask_login import login_user, logout_user, login_required, current_user
from app import db, bcrypt
from app.models import User
from app.auth.forms import RegistrationForm, LoginForm
from app.logging_config import audit_log

# A Blueprint groups related routes.  url_prefix means every route defined
# here is automatically prefixed with /auth — so /register becomes /auth/register.
auth = Blueprint('auth', __name__, url_prefix='/auth')


@auth.route('/register', methods=['GET', 'POST'])
def register():
    """
    GET  → render the empty registration form.
    POST → validate the form; if valid, hash the password and save the user.

    If the user is already logged in, skip the form and go to the dashboard.
    """
    if current_user.is_authenticated:
        return redirect(url_for('reports.dashboard'))

    form = RegistrationForm()

    if form.validate_on_submit():
        # bcrypt.generate_password_hash() applies a random salt automatically
        # and returns bytes; .decode('utf-8') converts to a plain string for storage.
        hashed_pw = bcrypt.generate_password_hash(form.password.data).decode('utf-8')
        user = User(name=form.name.data,
                    email=form.email.data,
                    password_hash=hashed_pw)
        db.session.add(user)
        db.session.commit()
        audit_log(f'register success email={form.email.data}')
        flash('Account created — you can now log in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html', form=form)


@auth.route('/login', methods=['GET', 'POST'])
def login():
    """
    Authenticate a user, enforcing account lockout after repeated failures.

    check_password_hash() re-hashes the submitted plaintext with the stored
    salt and compares.  The original plaintext is never stored anywhere.

    Lockout policy (from config): after MAX_LOGIN_ATTEMPTS consecutive
    failures the account is locked for LOCKOUT_MINUTES.  This throttles
    brute-force guessing without needing an external rate-limiter.
    """
    if current_user.is_authenticated:
        return redirect(url_for('reports.dashboard'))

    form = LoginForm()

    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()

        # 1) Locked account → refuse early, regardless of password
        if user and user.is_locked():
            audit_log(f'login blocked (locked) email={form.email.data}')
            flash('Account locked due to repeated failed logins. '
                  'Please try again later.', 'danger')
            return render_template('auth/login.html', form=form)

        # 2) Correct credentials → reset counters and log in
        if user and bcrypt.check_password_hash(user.password_hash,
                                               form.password.data):
            user.failed_logins = 0
            user.locked_until = None
            db.session.commit()
            login_user(user)
            audit_log(f'login success user={user.user_id}')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('reports.dashboard'))

        # 3) Wrong credentials → count the failure and maybe lock
        if user:
            user.failed_logins += 1
            if user.failed_logins >= current_app.config['MAX_LOGIN_ATTEMPTS']:
                minutes = current_app.config['LOCKOUT_MINUTES']
                now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
                user.locked_until = now + datetime.timedelta(minutes=minutes)
                user.failed_logins = 0
                audit_log(f'account locked user={user.user_id}')
                flash(f'Too many failed attempts. Account locked for '
                      f'{minutes} minutes.', 'danger')
                db.session.commit()
                return render_template('auth/login.html', form=form)
            db.session.commit()

        audit_log(f'login failure email={form.email.data}')
        # Deliberately vague message — don't tell attackers which part was wrong
        flash('Login failed. Please check your email and password.', 'danger')

    return render_template('auth/login.html', form=form)


@auth.route('/logout')
@login_required
def logout():
    """
    logout_user() clears the user_id from the session cookie.
    After this, current_user.is_authenticated returns False.
    """
    audit_log(f'logout user={current_user.user_id}')
    logout_user()
    return redirect(url_for('auth.login'))
