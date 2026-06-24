from datetime import datetime

from database.db import query_db


DAILY_OFFERS = {
    0: {"day": "Monday", "time": "10 AM - 2 PM", "percent": 5},
    1: {"day": "Tuesday", "time": "2 PM - 6 PM", "percent": 10},
    3: {"day": "Thursday", "time": "6 PM - 8 PM", "percent": 15},
    4: {"day": "Friday", "time": "7 PM - 11 PM", "percent": 15},
    5: {"day": "Saturday", "time": "11 PM - 2 AM", "percent": 20},
    6: {"day": "Sunday", "time": "11 PM - 2 AM", "percent": 20},
}

FIRST_BOOKING_COUPON = "COURTFIRST"
FIRST_BOOKING_DISCOUNT = 30.0


def get_today_offer(now: datetime | None = None) -> dict:
    today = now or datetime.now()
    offer = DAILY_OFFERS.get(today.weekday())
    if not offer:
        return {
            "available": False,
            "day": today.strftime("%A"),
            "title": "No offer for today",
            "time": "",
            "percent": 0,
            "description": "Wednesday has no active court offer.",
        }

    return {
        "available": True,
        "day": offer["day"],
        "title": f"{offer['day']} Court Offer",
        "time": offer["time"],
        "percent": offer["percent"],
        "description": f"{offer['percent']}% off from {offer['time']}.",
    }


def _offer_window_on_date(offer: dict, date) -> tuple | None:
    """Return (start_dt, end_dt) for the offer's time window on the given date,
    handling windows that cross midnight (e.g. 11 PM - 2 AM)."""
    from datetime import datetime as _dt, timedelta

    time_str = offer.get("time", "")
    try:
        start_str, end_str = [p.strip() for p in time_str.split("-")]
        start_t = _dt.strptime(start_str, "%I %p").time()
        end_t = _dt.strptime(end_str, "%I %p").time()
    except (ValueError, AttributeError):
        return None

    start_dt = _dt.combine(date, start_t)
    end_dt = _dt.combine(date, end_t)
    if end_t <= start_t:
        end_dt += timedelta(days=1)
    return start_dt, end_dt


def is_slot_in_offer_window(booking_date: str, start_time: str) -> dict:
    """Check whether a booking's slot start time falls within that day's
    (or the previous day's, for overnight windows) daily offer window."""
    from datetime import datetime as _dt, timedelta

    try:
        slot_dt = _dt.strptime(f"{booking_date} {start_time}", "%Y-%m-%d %H:%M")
    except ValueError:
        return {"available": False}

    for check_date in (slot_dt.date(), slot_dt.date() - timedelta(days=1)):
        offer = DAILY_OFFERS.get(check_date.weekday())
        if not offer:
            continue
        window = _offer_window_on_date(offer, check_date)
        if not window:
            continue
        start_dt, end_dt = window
        if start_dt <= slot_dt < end_dt:
            return {
                "available": True,
                "day": offer["day"],
                "title": f"{offer['day']} Court Offer",
                "time": offer["time"],
                "percent": offer["percent"],
                "description": f"{offer['percent']}% off from {offer['time']}.",
            }

    return {"available": False}


def calculate_slot_offer_discount(amount: float, booking_date: str, start_time: str) -> float:
    offer = is_slot_in_offer_window(booking_date, start_time)
    if not offer["available"]:
        return 0.0
    return round(float(amount) * offer["percent"] / 100, 2)


def calculate_daily_offer_discount(amount: float, now: datetime | None = None) -> float:
    offer = get_today_offer(now)
    if not offer["available"]:
        return 0.0
    return round(float(amount) * offer["percent"] / 100, 2)


def user_has_paid_booking(user_id: int) -> bool:
    row = query_db(
        "SELECT COUNT(*) AS cnt FROM payments WHERE user_id = ? AND status = 'paid'",
        (user_id,),
        one=True,
    )
    return bool(row and row["cnt"])


def validate_first_booking_coupon(user_id: int, code: str, amount: float) -> dict:
    normalized = (code or "").strip().upper()
    if not normalized:
        return {"valid": False, "discount": 0.0, "code": "", "message": ""}

    if normalized != FIRST_BOOKING_COUPON:
        return {
            "valid": False,
            "discount": 0.0,
            "code": normalized,
            "message": "Invalid coupon code.",
        }

    if user_has_paid_booking(user_id):
        return {
            "valid": False,
            "discount": 0.0,
            "code": normalized,
            "message": "COURTFIRST is only for your first successful booking.",
        }

    discount = min(FIRST_BOOKING_DISCOUNT, max(float(amount), 0.0))
    return {
        "valid": True,
        "discount": discount,
        "code": normalized,
        "message": f"COURTFIRST applied. You save Rs. {discount:.0f}.",
    }
