"""
General helpers for authentication, booking slots, tokens, and email.
"""

from __future__ import annotations

import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps
from typing import Iterable

from flask import current_app, flash, redirect, request, session, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer


DEFAULT_TOKEN_MAX_AGE = 60 * 60 * 24


def login_required(view_func):
    """Decorator that redirects anonymous users to login and preserves the target."""
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            if request.is_json or request.path.startswith("/api/"):
                return {"success": False, "message": "Login required."}, 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view_func(*args, **kwargs)

    return wrapper


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def generate_token(value: str, salt: str = "email-verify") -> str:
    """Create a signed timed token for email verification or password reset."""
    return _serializer().dumps(value, salt=salt)


def verify_token(
    token: str,
    salt: str = "email-verify",
    max_age: int = DEFAULT_TOKEN_MAX_AGE,
) -> str | None:
    """Return token payload, or None when the token is invalid/expired."""
    try:
        return _serializer().loads(token, salt=salt, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def generate_time_slots(
    open_time: str = "06:00",
    close_time: str = "22:00",
    duration: float = 1.0,
    interval_minutes: int | None = None,
) -> list[dict]:
    """
    Build available slot labels between venue opening and closing time.
    Returns: [{"start": "06:00", "end": "07:00", "label": "06:00 - 07:00"}]
    """
    interval_minutes = interval_minutes or current_app.config.get(
        "BOOKING_SLOT_DURATION_MINUTES",
        60,
    )
    duration_minutes = int(float(duration) * 60)

    start_dt = datetime.strptime(open_time, "%H:%M")
    close_dt = datetime.strptime(close_time, "%H:%M")

    if close_dt <= start_dt:
        close_dt += timedelta(days=1)

    slots = []
    cursor = start_dt
    step = timedelta(minutes=interval_minutes)
    length = timedelta(minutes=duration_minutes)

    while cursor + length <= close_dt:
        end_dt = cursor + length
        slots.append({
            "start": cursor.strftime("%H:%M"),
            "end": end_dt.strftime("%H:%M"),
            "label": f"{cursor.strftime('%H:%M')} - {end_dt.strftime('%H:%M')}",
        })
        cursor += step

    return slots


def format_currency(amount: float, currency: str = "INR") -> str:
    """Format a numeric amount for display."""
    symbol = "Rs. " if currency.upper() == "INR" else f"{currency.upper()} "
    return f"{symbol}{float(amount):,.2f}"


def format_date(value: str, in_fmt: str = "%Y-%m-%d", out_fmt: str = "%d %b %Y") -> str:
    """Format a date string, returning the original value if parsing fails."""
    try:
        return datetime.strptime(value, in_fmt).strftime(out_fmt)
    except (TypeError, ValueError):
        return value or ""


def _external_url(endpoint: str, **values) -> str:
    """Build an external URL, falling back to a relative URL in local dev."""
    try:
        return url_for(endpoint, _external=True, **values)
    except RuntimeError:
        return url_for(endpoint, **values)


def _send_email(to_email: str, subject: str, body: str, html: str | None = None) -> bool:
    """
    Send an email using SMTP settings from config.
    Returns False when SMTP credentials are not configured.
    """
    username = current_app.config.get("MAIL_USERNAME", "")
    password = current_app.config.get("MAIL_PASSWORD", "")
    sender = current_app.config.get("MAIL_DEFAULT_SENDER", username)
    server = current_app.config.get("MAIL_SERVER", "smtp.gmail.com")

    if not username or not password:
        current_app.logger.info("Email skipped because MAIL_USERNAME/PASSWORD is not configured.")
        return False

    if server == "smtp.gmail.com" and sender != username:
        sender = username

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")

    port = int(current_app.config.get("MAIL_PORT", 587))
    use_ssl = current_app.config.get("MAIL_USE_SSL", False)
    use_tls = current_app.config.get("MAIL_USE_TLS", True)

    smtp_cls = smtplib.SMTP_SSL if use_ssl else smtplib.SMTP
    with smtp_cls(server, port, timeout=15) as smtp:
        if use_tls and not use_ssl:
            smtp.starttls()
        smtp.login(username, password)
        smtp.send_message(msg)

    return True


def send_verification_email(email: str, first_name: str, token: str) -> bool:
    """Send an account verification email."""
    link = _external_url("auth.verify_email", token=token)
    name = first_name or "there"
    body = (
        f"Hi {name},\n\n"
        "Welcome to CourtBook. Please verify your email using this link:\n"
        f"{link}\n\n"
        "This link expires in 24 hours."
    )
    html = f"""
    <p>Hi {name},</p>
    <p>Welcome to CourtBook. Please verify your email using the link below:</p>
    <p><a href="{link}">Verify email</a></p>
    <p>This link expires in 24 hours.</p>
    """
    return _send_email(email, "Verify your CourtBook email", body, html)


def send_reset_email(email: str, first_name: str, token: str) -> bool:
    """Send a password reset email."""
    link = _external_url("auth.reset_password", token=token)
    name = first_name or "there"
    body = (
        f"Hi {name},\n\n"
        "Use this link to reset your CourtBook password:\n"
        f"{link}\n\n"
        "If you did not request this, you can ignore this email."
    )
    html = f"""
    <p>Hi {name},</p>
    <p>Use the link below to reset your CourtBook password:</p>
    <p><a href="{link}">Reset password</a></p>
    <p>If you did not request this, you can ignore this email.</p>
    """
    return _send_email(email, "Reset your CourtBook password", body, html)


def send_booking_confirmation_email(user, booking: dict, payment: dict) -> bool:
    """Send a successful booking confirmation email."""
    to_email = getattr(user, "email", "")
    if not to_email:
        return False

    name = getattr(user, "first_name", "") or "there"
    booking_ref = booking.get("booking_ref") or booking.get("reference") or ""
    sport = booking.get("sport_name", "your sport")
    venue = booking.get("venue_name", "the venue")
    court = booking.get("court_name", "your court")
    date = booking.get("booking_date", "")
    start = booking.get("start_time", "")
    amount = payment.get("amount", booking.get("total", 0))

    body = (
        f"Hi {name},\n\n"
        "Your CourtBook booking is confirmed.\n\n"
        f"Booking Ref: {booking_ref}\n"
        f"Sport: {sport}\n"
        f"Venue: {venue}\n"
        f"Court: {court}\n"
        f"Date/Time: {date} at {start}\n"
        f"Paid: {format_currency(amount)}\n\n"
        "See you on court!"
    )
    html_lines = [
        f"<p>Hi {name},</p>",
        "<p>Your CourtBook booking is confirmed.</p>",
        "<ul>",
        f"<li><strong>Booking Ref:</strong> {booking_ref}</li>",
        f"<li><strong>Sport:</strong> {sport}</li>",
        f"<li><strong>Venue:</strong> {venue}</li>",
        f"<li><strong>Court:</strong> {court}</li>",
        f"<li><strong>Date/Time:</strong> {date} at {start}</li>",
        f"<li><strong>Paid:</strong> {format_currency(amount)}</li>",
        "</ul>",
        "<p>See you on court!</p>",
    ]
    return _send_email(
        to_email,
        f"Booking confirmed {booking_ref}".strip(),
        body,
        "\n".join(html_lines),
    )


def allowed_file(filename: str, allowed_extensions: Iterable[str] | None = None) -> bool:
    """Return True when filename has an allowed upload extension."""
    allowed = allowed_extensions or current_app.config.get("ALLOWED_EXTENSIONS", set())
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed
