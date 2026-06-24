"""
Validation helpers for forms and API payloads.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta


EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9\s().-]{7,18}[0-9]$")


def validate_email(email: str) -> bool:
    """Return True when the value looks like a valid email address."""
    if not email:
        return False
    return EMAIL_RE.fullmatch(email.strip()) is not None


def validate_phone(phone: str) -> bool:
    """Return True for a practical international phone number format."""
    if not phone:
        return False

    value = phone.strip()
    digits = re.sub(r"\D", "", value)
    return PHONE_RE.fullmatch(value) is not None and 8 <= len(digits) <= 15


def validate_password(password: str) -> bool:
    """
    Enforce the app's basic password rule:
    at least 8 characters with at least one letter and one number.
    """
    if not password or len(password) < 8:
        return False
    return bool(re.search(r"[A-Za-z]", password) and re.search(r"\d", password))


def validate_required(value: object) -> bool:
    """Return True when a form value is present after trimming."""
    return bool(str(value).strip()) if value is not None else False


def validate_date(value: str, fmt: str = "%Y-%m-%d") -> bool:
    """Return True when value matches the expected date format."""
    try:
        datetime.strptime(value, fmt)
        return True
    except (TypeError, ValueError):
        return False


def validate_time(value: str, fmt: str = "%H:%M") -> bool:
    """Return True when value matches the expected 24-hour time format."""
    try:
        datetime.strptime(value, fmt)
        return True
    except (TypeError, ValueError):
        return False


def validate_booking_date(value: str, advance_days: int = 30) -> bool:
    """Return True when the booking date is today through advance_days ahead."""
    try:
        booking_date = datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return False

    today = datetime.utcnow().date()
    return today <= booking_date <= today + timedelta(days=advance_days)


def validate_positive_number(value: object, minimum: float = 0) -> bool:
    """Return True when value can be parsed as a number greater than minimum."""
    try:
        return float(value) > minimum
    except (TypeError, ValueError):
        return False
