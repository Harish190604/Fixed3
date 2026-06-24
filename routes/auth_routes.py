"""
routes/auth_routes.py
─────────────────────
Handles: register, login, logout, forgot/reset password, email verification.
"""

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, session, flash, jsonify, current_app
)
from models.user import User
from utils.validators import validate_email, validate_password, validate_phone
from utils.helper import send_verification_email, send_reset_email, generate_token

auth_bp = Blueprint('auth', __name__)


# ── Register ──────────────────────────────────────────────────────────────────
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('index'))

    if request.method == 'GET':
        return render_template('register.html')

    # ── Collect form data ─────────────────────────────────────────────────────
    first_name = request.form.get('first_name', '').strip()
    last_name  = request.form.get('last_name',  '').strip()
    email      = request.form.get('email',      '').strip().lower()
    phone      = request.form.get('phone',      '').strip()
    password   = request.form.get('password',   '')
    confirm    = request.form.get('confirm_password', '')
    terms      = request.form.get('terms')

    # ── Validation ────────────────────────────────────────────────────────────
    errors = []
    if not first_name:
        errors.append('First name is required.')
    if not last_name:
        errors.append('Last name is required.')
    if not validate_email(email):
        errors.append('Please enter a valid email address.')
    if phone and not validate_phone(phone):
        errors.append('Please enter a valid phone number.')
    if not validate_password(password):
        errors.append('Password must be at least 8 characters with letters and numbers.')
    if password != confirm:
        errors.append('Passwords do not match.')
    if not terms:
        errors.append('You must accept the Terms of Service.')

    if errors:
        return render_template('register.html', errors=errors,
                               first_name=first_name, last_name=last_name,
                               email=email, phone=phone)

    # ── Create user ───────────────────────────────────────────────────────────
    user = User.create(first_name, last_name, email, password, phone)
    if user is None:
        return render_template('register.html',
                               errors=['An account with this email already exists.'],
                               email=email)

    # Send verification email (non-blocking — ignore failures in dev)
    verification_sent = False
    try:
        token = generate_token(user.email)
        verification_sent = send_verification_email(user.email, user.first_name, token)
    except Exception as exc:
        current_app.logger.warning("Verification email failed for %s: %s", user.email, exc)

    # Auto-login after registration
    session.permanent = True
    session['user_id']    = user.id
    session['user_email'] = user.email
    session['user_name']  = user.first_name

    if verification_sent:
        flash('Welcome to CourtYard! A verification email has been sent to your registered email.', 'success')
    else:
        flash('Welcome to CourtYard! Your account was created, but the verification email could not be sent. Check the mail settings and try again.', 'warning')
    return redirect(url_for('profile'))


# ── Login ─────────────────────────────────────────────────────────────────────
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('index'))

    if request.method == 'GET':
        return render_template('login.html')

    email    = request.form.get('email',    '').strip().lower()
    password = request.form.get('password', '')
    remember = request.form.get('remember') == 'on'

    if not email or not password:
        return render_template('login.html',
                               error='Please enter your email and password.',
                               email=email)

    user = User.find_by_email(email)

    if not user or not user.check_password(password):
        return render_template('login.html',
                               error='Invalid email or password.',
                               email=email)

    if not user.is_active:
        return render_template('login.html',
                               error='Your account has been deactivated. Contact support.',
                               email=email)

    # Set session
    session.permanent = remember
    session['user_id']    = user.id
    session['user_email'] = user.email
    session['user_name']  = user.first_name

    flash(f'Welcome back, {user.first_name}!', 'success')

    next_page = request.args.get('next')
    return redirect(next_page or url_for('index'))


# ── Logout ────────────────────────────────────────────────────────────────────
@auth_bp.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


# ── Forgot password ───────────────────────────────────────────────────────────
@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'GET':
        return render_template('login.html', show_forgot=True)

    email = request.form.get('email', '').strip().lower()
    if not validate_email(email):
        return render_template('login.html', show_forgot=True,
                               forgot_error='Please enter a valid email address.')

    user = User.find_by_email(email)
    # Always show success to prevent email enumeration
    if user:
        try:
            token = generate_token(user.email, salt='password-reset')
            send_reset_email(user.email, user.first_name, token)
        except Exception:
            pass

    return render_template('login.html', show_forgot=True,
                           forgot_success='If that email exists, a reset link has been sent.')


# ── Reset password ────────────────────────────────────────────────────────────
@auth_bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token: str):
    from utils.helper import verify_token
    email = verify_token(token, salt='password-reset')
    if not email:
        flash('This reset link is invalid or has expired.', 'danger')
        return redirect(url_for('auth.forgot_password'))

    if request.method == 'GET':
        return render_template('login.html', show_reset=True, token=token)

    password = request.form.get('password', '')
    confirm  = request.form.get('confirm_password', '')

    if not validate_password(password):
        return render_template('login.html', show_reset=True, token=token,
                               reset_error='Password must be at least 8 characters.')
    if password != confirm:
        return render_template('login.html', show_reset=True, token=token,
                               reset_error='Passwords do not match.')

    user = User.find_by_email(email)
    if not user:
        flash('Account not found.', 'danger')
        return redirect(url_for('auth.login'))

    user.update_password(password)
    flash('Password updated successfully. Please log in.', 'success')
    return redirect(url_for('auth.login'))


# ── Email verification ────────────────────────────────────────────────────────
@auth_bp.route('/verify-email/<token>')
def verify_email(token: str):
    from utils.helper import verify_token
    email = verify_token(token, salt='email-verify')
    if not email:
        flash('This verification link is invalid or has expired.', 'danger')
        return redirect(url_for('index'))

    user = User.find_by_email(email)
    if user and not user.is_verified:
        user.verify_account()
        flash('Your email has been verified!', 'success')
    return redirect(url_for('index'))


# ── API: check email availability (AJAX) ─────────────────────────────────────
@auth_bp.route('/api/check-email', methods=['POST'])
def check_email():
    email = request.json.get('email', '').strip().lower()
    exists = User.find_by_email(email) is not None
    return jsonify({'available': not exists})


# ── Profile update (POST from profile page) ──────────────────────────────────
@auth_bp.route('/profile/update', methods=['POST'])
def update_profile():
    if 'user_id' not in session:
        if request.is_json:
            return jsonify({'success': False, 'message': 'Not logged in.'}), 401
        flash('Please log in again before saving your profile.', 'warning')
        return redirect(url_for('auth.login', next=url_for('profile')))

    user = User.find_by_id(session['user_id'])
    if not user:
        return jsonify({'success': False, 'message': 'User not found.'}), 404

    allowed_fields = ['first_name', 'last_name', 'phone', 'dob', 'gender', 'city']
    kwargs = {f: request.form.get(f, '').strip()
              for f in allowed_fields if request.form.get(f)}

    user.update_profile(**kwargs)
    session['user_id'] = user.id
    session['user_email'] = user.email
    session['user_name'] = user.first_name
    session.modified = True

    if request.is_json:
        return jsonify({'success': True, 'message': 'Profile updated.'})
    flash('Profile updated successfully.', 'success')
    return redirect(url_for('profile'))


# ── Change password (POST from profile page) ─────────────────────────────────
@auth_bp.route('/profile/change-password', methods=['POST'])
def change_password():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Not logged in.'}), 401

    user        = User.find_by_id(session['user_id'])
    current_pwd = request.form.get('current_password', '')
    new_pwd     = request.form.get('new_password', '')
    confirm_pwd = request.form.get('confirm_password', '')

    if not user.check_password(current_pwd):
        return jsonify({'success': False, 'message': 'Current password is incorrect.'})
    if not validate_password(new_pwd):
        return jsonify({'success': False,
                        'message': 'New password must be at least 8 characters.'})
    if new_pwd != confirm_pwd:
        return jsonify({'success': False, 'message': 'Passwords do not match.'})

    user.update_password(new_pwd)
    return jsonify({'success': True, 'message': 'Password changed successfully.'})


# ── Sport preferences (POST from profile page) ────────────────────────────────
@auth_bp.route('/profile/sport-preferences', methods=['POST'])
def update_sport_preferences():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Not logged in.'}), 401

    sport_ids = request.json.get('sport_ids', [])
    user      = User.find_by_id(session['user_id'])
    user.set_sport_preferences([int(s) for s in sport_ids])
    return jsonify({'success': True, 'message': 'Preferences saved.'})
