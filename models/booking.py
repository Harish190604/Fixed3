"""
models/booking.py
─────────────────
Booking model — full lifecycle: pending → confirmed → completed / cancelled.
Generates human-friendly booking references (CBK-2025-XXXXX).
"""

import random
import string
from datetime import datetime, timedelta
from database.db import query_db, execute_db, row_to_dict


def _generate_ref() -> str:
    """Generate a unique booking reference like CBK-2025-00847."""
    year   = datetime.utcnow().year
    suffix = ''.join(random.choices(string.digits, k=5))
    return f"CBK-{year}-{suffix}"


class Booking:
    # Status constants
    PENDING   = 'pending'
    CONFIRMED = 'confirmed'
    COMPLETED = 'completed'
    CANCELLED = 'cancelled'

    # ── Constructor ───────────────────────────────────────────────────────────
    def __init__(self, row: dict):
        self.id             = row.get('id')
        self.booking_ref    = row.get('booking_ref', '')
        self.user_id        = row.get('user_id')
        self.court_id       = row.get('court_id')
        self.sport_id       = row.get('sport_id')
        self.venue_id       = row.get('venue_id')
        self.booking_date   = row.get('booking_date', '')
        self.start_time     = row.get('start_time', '')
        self.end_time       = row.get('end_time', '')
        self.duration_hours = float(row.get('duration_hours', 1.0))
        self.num_players    = int(row.get('num_players', 2))
        self.status         = row.get('status', self.PENDING)
        self.notes          = row.get('notes', '')
        self.created_at     = row.get('created_at')
        self.updated_at     = row.get('updated_at')

    # ── Create ────────────────────────────────────────────────────────────────
    @classmethod
    def create(cls,
               user_id:        int,
               court_id:       int,
               sport_id:       int,
               venue_id:       int,
               booking_date:   str,
               start_time:     str,
               duration_hours: float  = 1.0,
               num_players:    int    = 2,
               notes:          str    = '') -> 'Booking | None':
        """
        Create a new booking.
        Calculates end_time from start_time + duration_hours.
        Returns None if the court is no longer available (race condition guard).
        """
        # Calculate end time
        start_dt = datetime.strptime(f"{booking_date} {start_time}", "%Y-%m-%d %H:%M")
        end_dt   = start_dt + timedelta(hours=duration_hours)
        end_time = end_dt.strftime("%H:%M")

        # Double-check availability before inserting
        conflict = query_db(
            """SELECT id FROM bookings
               WHERE court_id    = ?
               AND   booking_date = ?
               AND   status      IN ('pending','confirmed')
               AND   start_time  <  ?
               AND   end_time    >  ?""",
            (court_id, booking_date, end_time, start_time),
            one=True
        )
        if conflict:
            return None     # slot just got taken

        # Generate a unique booking ref (retry on collision)
        for _ in range(5):
            ref = _generate_ref()
            if not query_db("SELECT id FROM bookings WHERE booking_ref = ?", (ref,), one=True):
                break

        now = datetime.utcnow().isoformat()
        bid = execute_db(
            """INSERT INTO bookings
               (booking_ref, user_id, court_id, sport_id, venue_id,
                booking_date, start_time, end_time, duration_hours,
                num_players, notes, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (ref, user_id, court_id, sport_id, venue_id,
             booking_date, start_time, end_time, duration_hours,
             num_players, notes, now, now)
        )
        return cls.find_by_id(bid)

    # ── Read ──────────────────────────────────────────────────────────────────
    @classmethod
    def find_by_id(cls, booking_id: int) -> 'Booking | None':
        row = query_db("SELECT * FROM bookings WHERE id = ?", (booking_id,), one=True)
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def find_by_ref(cls, ref: str) -> 'Booking | None':
        row = query_db("SELECT * FROM bookings WHERE booking_ref = ?", (ref,), one=True)
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def get_by_user(cls, user_id: int, status: str = None) -> list['Booking']:
        """Return all bookings for a user, optionally filtered by status."""
        if status:
            rows = query_db(
                "SELECT * FROM bookings WHERE user_id = ? AND status = ? ORDER BY booking_date DESC, start_time DESC",
                (user_id, status)
            )
        else:
            rows = query_db(
                "SELECT * FROM bookings WHERE user_id = ? ORDER BY booking_date DESC, start_time DESC",
                (user_id,)
            )
        return [cls(row_to_dict(r)) for r in rows]

    @classmethod
    def get_upcoming_by_user(cls, user_id: int) -> list['Booking']:
        today = datetime.utcnow().strftime('%Y-%m-%d')
        rows  = query_db(
            """SELECT * FROM bookings
               WHERE user_id = ?
               AND   booking_date >= ?
               AND   status IN ('pending','confirmed')
               ORDER BY booking_date ASC, start_time ASC""",
            (user_id, today)
        )
        return [cls(row_to_dict(r)) for r in rows]

    @classmethod
    def get_by_court_and_date(cls, court_id: int, booking_date: str) -> list['Booking']:
        rows = query_db(
            """SELECT * FROM bookings
               WHERE court_id = ? AND booking_date = ?
               AND   status IN ('pending','confirmed')
               ORDER BY start_time""",
            (court_id, booking_date)
        )
        return [cls(row_to_dict(r)) for r in rows]

    # ── Status transitions ────────────────────────────────────────────────────
    def _set_status(self, new_status: str) -> None:
        execute_db(
            "UPDATE bookings SET status = ?, updated_at = ? WHERE id = ?",
            (new_status, datetime.utcnow().isoformat(), self.id)
        )
        self.status = new_status

    def confirm(self)  -> None: self._set_status(self.CONFIRMED)
    def complete(self) -> None: self._set_status(self.COMPLETED)
    def cancel(self)   -> None: self._set_status(self.CANCELLED)

    def can_cancel(self, cancellation_hours: int = 2) -> bool:
        """
        Return True if cancellation is still allowed
        (i.e. more than `cancellation_hours` before the slot starts).
        """
        slot_dt = datetime.strptime(
            f"{self.booking_date} {self.start_time}", "%Y-%m-%d %H:%M"
        )
        return datetime.utcnow() < slot_dt - timedelta(hours=cancellation_hours)

    # ── Rich detail ───────────────────────────────────────────────────────────
    def get_full_detail(self) -> dict:
        """
        Return booking dict enriched with sport, venue and court names
        by joining related tables.
        """
        row = query_db(
            """SELECT b.*,
                      s.name  AS sport_name,  s.icon AS sport_icon,
                      v.name  AS venue_name,  v.area AS venue_area,
                      v.address AS venue_address,
                      c.name  AS court_name,  c.price_per_hour
               FROM   bookings b
               JOIN   sports   s ON s.id = b.sport_id
               JOIN   venues   v ON v.id = b.venue_id
               JOIN   courts   c ON c.id = b.court_id
               WHERE  b.id = ?""",
            (self.id,), one=True
        )
        return row_to_dict(row) if row else self.to_dict()

    # ── Serialise ─────────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            'id':             self.id,
            'booking_ref':    self.booking_ref,
            'user_id':        self.user_id,
            'court_id':       self.court_id,
            'sport_id':       self.sport_id,
            'venue_id':       self.venue_id,
            'booking_date':   self.booking_date,
            'start_time':     self.start_time,
            'end_time':       self.end_time,
            'duration_hours': self.duration_hours,
            'num_players':    self.num_players,
            'status':         self.status,
            'notes':          self.notes,
            'created_at':     self.created_at,
            'updated_at':     self.updated_at,
        }

    def __repr__(self):
        return f"<Booking ref={self.booking_ref} status={self.status}>"