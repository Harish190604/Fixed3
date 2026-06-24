"""
models/court.py
───────────────
Three tightly related models:
  Sport  — e.g. Badminton, Billiards
  Venue  — physical location with multiple courts
  Court  — a single bookable court inside a venue
"""

import json
from datetime import date, time as dtime
from database.db import query_db, execute_db, row_to_dict, rows_to_list


# ═══════════════════════════════════════════════════════════════════
# SPORT
# ═══════════════════════════════════════════════════════════════════
class Sport:
    def __init__(self, row: dict):
        self.id          = row.get('id')
        self.name        = row.get('name', '')
        self.icon        = row.get('icon', '🏸')
        self.description = row.get('description', '')
        self.base_price  = float(row.get('base_price', 150.0))
        self.is_active   = bool(row.get('is_active', 1))

    # ── Read ──────────────────────────────────────────────────────────────────
    @classmethod
    def get_all(cls, active_only: bool = True) -> list['Sport']:
        sql  = "SELECT * FROM sports"
        if active_only:
            sql += """ WHERE is_active = 1
                       AND EXISTS (
                         SELECT 1 FROM courts
                         WHERE courts.sport_id = sports.id
                         AND courts.is_active = 1
                       )"""
        sql += " ORDER BY name"
        return [cls(row_to_dict(r)) for r in query_db(sql)]

    @classmethod
    def find_by_id(cls, sport_id: int) -> 'Sport | None':
        row = query_db("SELECT * FROM sports WHERE id = ?", (sport_id,), one=True)
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def find_by_name(cls, name: str) -> 'Sport | None':
        row = query_db("SELECT * FROM sports WHERE name = ?", (name,), one=True)
        return cls(row_to_dict(row)) if row else None

    # ── Write ─────────────────────────────────────────────────────────────────
    @classmethod
    def create(cls, name: str, icon: str, description: str,
               base_price: float) -> 'Sport':
        sid = execute_db(
            "INSERT INTO sports (name, icon, description, base_price) VALUES (?,?,?,?)",
            (name, icon, description, base_price)
        )
        return cls.find_by_id(sid)

    def to_dict(self) -> dict:
        return {
            'id':          self.id,
            'name':        self.name,
            'icon':        self.icon,
            'description': self.description,
            'base_price':  self.base_price,
            'is_active':   self.is_active,
        }

    def __repr__(self):
        return f"<Sport id={self.id} name={self.name}>"


# ═══════════════════════════════════════════════════════════════════
# VENUE
# ═══════════════════════════════════════════════════════════════════
class Venue:
    def __init__(self, row: dict):
        self.id          = row.get('id')
        self.name        = row.get('name', '')
        self.address     = row.get('address', '')
        self.area        = row.get('area', '')
        self.city        = row.get('city', 'Chennai')
        self.pincode     = row.get('pincode', '')
        self.latitude    = row.get('latitude')
        self.longitude   = row.get('longitude')
        self.phone       = row.get('phone', '')
        self.email       = row.get('email', '')
        self.open_time   = row.get('open_time', '06:00')
        self.close_time  = row.get('close_time', '22:00')
        self.rating      = float(row.get('rating', 4.5))
        self._amenities  = row.get('amenities', '[]')
        self.image       = row.get('image', 'venue_default.jpg')
        self.is_active   = bool(row.get('is_active', 1))
        self.created_at  = row.get('created_at')

    @property
    def amenities(self) -> list[str]:
        try:
            return json.loads(self._amenities)
        except (TypeError, json.JSONDecodeError):
            return []

    # ── Read ──────────────────────────────────────────────────────────────────
    @classmethod
    def get_all(cls, active_only: bool = True) -> list['Venue']:
        sql  = "SELECT * FROM venues"
        sql += " WHERE is_active = 1" if active_only else ""
        sql += " ORDER BY name"
        return [cls(row_to_dict(r)) for r in query_db(sql)]

    @classmethod
    def find_by_id(cls, venue_id: int) -> 'Venue | None':
        row = query_db("SELECT * FROM venues WHERE id = ?", (venue_id,), one=True)
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def find_by_area(cls, area: str) -> list['Venue']:
        rows = query_db(
            "SELECT * FROM venues WHERE area LIKE ? AND is_active = 1 ORDER BY rating DESC",
            (f"%{area}%",)
        )
        return [cls(row_to_dict(r)) for r in rows]

    @classmethod
    def search(cls, keyword: str) -> list['Venue']:
        """Search by name, area, city, address or pincode (case-insensitive)."""
        k = f"%{keyword}%"
        rows = query_db(
            """SELECT * FROM venues
               WHERE is_active = 1
               AND (name LIKE ? OR area LIKE ? OR address LIKE ? OR city LIKE ? OR pincode LIKE ?)
               ORDER BY rating DESC""",
            (k, k, k, k, k)
        )
        return [cls(row_to_dict(r)) for r in rows]

    @classmethod
    def get_distinct_cities(cls) -> list[str]:
        """Return sorted list of all unique cities that have active venues."""
        rows = query_db(
            "SELECT DISTINCT city FROM venues WHERE is_active = 1 ORDER BY city"
        )
        return [r['city'] for r in rows]

    def get_courts(self, sport_id: int = None) -> list['Court']:
        """Return all courts in this venue, optionally filtered by sport."""
        if sport_id:
            rows = query_db(
                "SELECT * FROM courts WHERE venue_id = ? AND sport_id = ? AND is_active = 1",
                (self.id, sport_id)
            )
        else:
            rows = query_db(
                "SELECT * FROM courts WHERE venue_id = ? AND is_active = 1",
                (self.id,)
            )
        return [Court(row_to_dict(r)) for r in rows]

    def to_dict(self) -> dict:
        return {
            'id':         self.id,
            'name':       self.name,
            'address':    self.address,
            'area':       self.area,
            'city':       self.city,
            'pincode':    self.pincode,
            'latitude':   self.latitude,
            'longitude':  self.longitude,
            'phone':      self.phone,
            'email':      self.email,
            'open_time':  self.open_time,
            'close_time': self.close_time,
            'rating':     self.rating,
            'amenities':  self.amenities,
            'image':      self.image,
            'is_active':  self.is_active,
        }

    def __repr__(self):
        return f"<Venue id={self.id} name={self.name}>"


# ═══════════════════════════════════════════════════════════════════
# COURT
# ═══════════════════════════════════════════════════════════════════
class Court:
    def __init__(self, row: dict):
        self.id             = row.get('id')
        self.venue_id       = row.get('venue_id')
        self.sport_id       = row.get('sport_id')
        self.name           = row.get('name', '')
        self.court_type     = row.get('court_type', '')
        self.price_per_hour = float(row.get('price_per_hour', 150.0))
        self._amenities     = row.get('amenities', '[]')
        self.is_active      = bool(row.get('is_active', 1))
        self.created_at     = row.get('created_at')

    @property
    def amenities(self) -> list[str]:
        try:
            return json.loads(self._amenities)
        except (TypeError, json.JSONDecodeError):
            return []

    # ── Read ──────────────────────────────────────────────────────────────────
    @classmethod
    def find_by_id(cls, court_id: int) -> 'Court | None':
        row = query_db("SELECT * FROM courts WHERE id = ?", (court_id,), one=True)
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def find_by_venue(cls, venue_id: int, sport_id: int = None) -> list['Court']:
        if sport_id:
            rows = query_db(
                "SELECT * FROM courts WHERE venue_id = ? AND sport_id = ? AND is_active = 1",
                (venue_id, sport_id)
            )
        else:
            rows = query_db(
                "SELECT * FROM courts WHERE venue_id = ? AND is_active = 1",
                (venue_id,)
            )
        return [cls(row_to_dict(r)) for r in rows]

    @classmethod
    def find_by_sport(cls, sport_id: int) -> list['Court']:
        rows = query_db(
            "SELECT * FROM courts WHERE sport_id = ? AND is_active = 1",
            (sport_id,)
        )
        return [cls(row_to_dict(r)) for r in rows]

    # ── Availability check ────────────────────────────────────────────────────
    def is_available(self, booking_date: str, start_time: str, end_time: str) -> bool:
        """
        Return True if no confirmed/pending booking overlaps the given slot.
        booking_date : 'YYYY-MM-DD'
        start_time   : 'HH:MM'
        end_time     : 'HH:MM'
        """
        conflict = query_db(
            """SELECT id FROM bookings
               WHERE court_id    = ?
               AND   booking_date = ?
               AND   status      IN ('pending', 'confirmed')
               AND   start_time  <  ?
               AND   end_time    >  ?""",
            (self.id, booking_date, end_time, start_time),
            one=True
        )
        return conflict is None

    @classmethod
    def get_available(cls, sport_id: int, venue_id: int,
                      booking_date: str, start_time: str,
                      end_time: str) -> list['Court']:
        """
        Return all active courts for a sport+venue that have no
        conflicting booking in the requested time window.
        """
        all_courts = cls.find_by_venue(venue_id, sport_id)
        return [c for c in all_courts if c.is_available(booking_date, start_time, end_time)]

    # ── Price calculation ─────────────────────────────────────────────────────
    def calculate_price(self, duration_hours: float) -> float:
        return round(self.price_per_hour * duration_hours, 2)

    # ── Write ─────────────────────────────────────────────────────────────────
    @classmethod
    def create(cls, venue_id: int, sport_id: int, name: str, court_type: str,
               price_per_hour: float, amenities: list = None) -> 'Court':
        amenities_json = json.dumps(amenities or [])
        cid = execute_db(
            """INSERT INTO courts (venue_id, sport_id, name, court_type, price_per_hour, amenities)
               VALUES (?,?,?,?,?,?)""",
            (venue_id, sport_id, name, court_type, price_per_hour, amenities_json)
        )
        return cls.find_by_id(cid)

    def to_dict(self) -> dict:
        return {
            'id':             self.id,
            'venue_id':       self.venue_id,
            'sport_id':       self.sport_id,
            'name':           self.name,
            'court_type':     self.court_type,
            'price_per_hour': self.price_per_hour,
            'amenities':      self.amenities,
            'is_active':      self.is_active,
        }

    def __repr__(self):
        return f"<Court id={self.id} name={self.name} venue_id={self.venue_id}>"
