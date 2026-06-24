"""
Small session helpers used by routes and templates.
"""

from __future__ import annotations

from flask import session


USER_SESSION_KEYS = ("user_id", "user_email", "user_name")
BOOKING_SESSION_KEYS = (
    "booking_sport_id",
    "booking_sport_name",
    "booking_sport_icon",
    "booking_date",
    "booking_start_time",
    "booking_duration",
    "booking_num_players",
    "booking_notes",
    "booking_venue_id",
    "booking_venue_name",
    "booking_court_id",
    "booking_court_name",
    "current_booking_id",
    "applied_coupon",
    "applied_discount",
)


def is_logged_in() -> bool:
    """Return True when a user session is active."""
    return "user_id" in session


def current_user_id(default=None):
    """Return the current user's id from the Flask session."""
    return session.get("user_id", default)


def current_user_email(default: str = "") -> str:
    """Return the current user's email from the Flask session."""
    return session.get("user_email", default)


def current_user_name(default: str = "Guest") -> str:
    """Return the current user's display name from the Flask session."""
    return session.get("user_name", default)


def login_user_session(user, remember: bool = False) -> None:
    """Store the common user fields in session after login/register."""
    session.permanent = remember
    session["user_id"] = user.id
    session["user_email"] = user.email
    session["user_name"] = getattr(user, "first_name", "") or getattr(user, "full_name", "")


def logout_user_session() -> None:
    """Clear the full Flask session."""
    session.clear()


def clear_booking_session() -> None:
    """Remove temporary booking and coupon data from session."""
    for key in BOOKING_SESSION_KEYS:
        session.pop(key, None)


def has_booking_progress(*required_keys: str) -> bool:
    """Return True when all requested booking keys exist in session."""
    keys = required_keys or BOOKING_SESSION_KEYS
    return all(key in session for key in keys)


def get_booking_data() -> dict:
    """Return only booking-related session values."""
    return {key: session.get(key) for key in BOOKING_SESSION_KEYS if key in session}
