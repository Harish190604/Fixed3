"""
models/user.py
──────────────
User model — registration, login, profile, loyalty points.
Uses Flask-Bcrypt for password hashing.
"""

from datetime import datetime
import bcrypt as _bcrypt
from werkzeug.security import generate_password_hash, check_password_hash as _wz_check
from database.db import query_db, execute_db, row_to_dict


class User:
    # ── Constructor ───────────────────────────────────────────────────────────
    def __init__(self, row: dict):
        self.id             = row.get('id')
        self.first_name     = row.get('first_name', '')
        self.last_name      = row.get('last_name', '')
        self.email          = row.get('email', '')
        self.phone          = row.get('phone', '')
        self.password_hash  = row.get('password_hash', '')
        self.dob            = row.get('dob')
        self.gender         = row.get('gender')
        self.city           = row.get('city', 'Chennai')
        self.profile_pic    = row.get('profile_pic', 'default.png')
        self.is_active      = bool(row.get('is_active', 1))
        self.is_verified    = bool(row.get('is_verified', 0))
        self.loyalty_points = row.get('loyalty_points', 0)
        self.created_at     = row.get('created_at')
        self.updated_at     = row.get('updated_at')

    # ── Properties ───────────────────────────────────────────────────────────
    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def initials(self) -> str:
        f = self.first_name[0].upper() if self.first_name else ''
        l = self.last_name[0].upper()  if self.last_name  else ''
        return f + l

    # ── Password helpers ──────────────────────────────────────────────────────
    @staticmethod
    def hash_password(plain: str) -> str:
        """Return a bcrypt hash — compatible with all existing DB entries."""
        return _bcrypt.hashpw(plain.encode('utf-8'), _bcrypt.gensalt()).decode('utf-8')

    def check_password(self, plain: str) -> bool:
        """
        Verify password against stored hash.
        Handles both bcrypt hashes ($2b$) from old flask-bcrypt entries
        and werkzeug pbkdf2 hashes from newer entries.
        """
        stored = self.password_hash or ''
        if not stored:
            return False
        try:
            if stored.startswith('$2b$') or stored.startswith('$2a$') or stored.startswith('$2y$'):
                # bcrypt hash (all existing users)
                return _bcrypt.checkpw(plain.encode('utf-8'), stored.encode('utf-8'))
            else:
                # werkzeug pbkdf2 hash (any new users created after the migration)
                return _wz_check(stored, plain)
        except Exception:
            return False

    # ── CRUD: create ──────────────────────────────────────────────────────────
    @classmethod
    def create(cls, first_name: str, last_name: str, email: str,
               password: str, phone: str = None) -> 'User | None':
        """
        Register a new user. Returns the created User object, or None if
        the email already exists.
        """
        if cls.find_by_email(email):
            return None                         # duplicate email

        pwd_hash = cls.hash_password(password)
        now      = datetime.utcnow().isoformat()
        user_id  = execute_db(
            """INSERT INTO users
               (first_name, last_name, email, phone, password_hash, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (first_name, last_name, email, phone, pwd_hash, now, now)
        )
        return cls.find_by_id(user_id)

    # ── CRUD: read ────────────────────────────────────────────────────────────
    @classmethod
    def find_by_id(cls, user_id: int) -> 'User | None':
        row = query_db("SELECT * FROM users WHERE id = ?", (user_id,), one=True)
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def find_by_email(cls, email: str) -> 'User | None':
        row = query_db("SELECT * FROM users WHERE email = ?", (email,), one=True)
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def get_all(cls) -> list['User']:
        rows = query_db("SELECT * FROM users ORDER BY created_at DESC")
        return [cls(row_to_dict(r)) for r in rows]

    # ── CRUD: update ──────────────────────────────────────────────────────────
    def update_profile(self, **kwargs) -> bool:
        """
        Update one or more profile fields.
        Allowed fields: first_name, last_name, phone, dob, gender, city, profile_pic
        """
        allowed = {'first_name', 'last_name', 'phone', 'dob', 'gender', 'city', 'profile_pic'}
        fields  = {k: v for k, v in kwargs.items() if k in allowed}
        if not fields:
            return False

        fields['updated_at'] = datetime.utcnow().isoformat()
        set_clause = ', '.join(f"{k} = ?" for k in fields)
        values     = list(fields.values()) + [self.id]

        execute_db(f"UPDATE users SET {set_clause} WHERE id = ?", tuple(values))

        # Refresh instance attributes
        for k, v in fields.items():
            setattr(self, k, v)
        return True

    def update_password(self, new_password: str) -> None:
        """Hash and save a new password."""
        new_hash = self.hash_password(new_password)
        execute_db(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (new_hash, datetime.utcnow().isoformat(), self.id)
        )
        self.password_hash = new_hash

    def verify_account(self) -> None:
        """Mark user email as verified."""
        execute_db(
            "UPDATE users SET is_verified = 1, updated_at = ? WHERE id = ?",
            (datetime.utcnow().isoformat(), self.id)
        )
        self.is_verified = True

    def deactivate(self) -> None:
        execute_db(
            "UPDATE users SET is_active = 0, updated_at = ? WHERE id = ?",
            (datetime.utcnow().isoformat(), self.id)
        )
        self.is_active = False

    def delete(self) -> None:
        execute_db("DELETE FROM users WHERE id = ?", (self.id,))

    # ── Loyalty points ────────────────────────────────────────────────────────
    def add_loyalty_points(self, amount_inr: float, points_per_100: int = 10) -> int:
        """
        Award loyalty points based on amount paid.
        Returns number of points added.
        """
        points_earned = int((amount_inr / 100) * points_per_100)
        if points_earned > 0:
            execute_db(
                "UPDATE users SET loyalty_points = loyalty_points + ? WHERE id = ?",
                (points_earned, self.id)
            )
            self.loyalty_points += points_earned
        return points_earned

    def redeem_loyalty_points(self, points: int) -> bool:
        """
        Deduct loyalty points. Returns False if not enough points.
        """
        if self.loyalty_points < points:
            return False
        execute_db(
            "UPDATE users SET loyalty_points = loyalty_points - ? WHERE id = ?",
            (points, self.id)
        )
        self.loyalty_points -= points
        return True

    # ── Sport preferences ─────────────────────────────────────────────────────
    def get_sport_preferences(self) -> list[int]:
        """Return list of sport IDs the user has marked as favourites."""
        rows = query_db(
            "SELECT sport_id FROM user_sport_preferences WHERE user_id = ?",
            (self.id,)
        )
        return [r['sport_id'] for r in rows]

    def set_sport_preferences(self, sport_ids: list[int]) -> None:
        """Replace all sport preferences for this user."""
        execute_db(
            "DELETE FROM user_sport_preferences WHERE user_id = ?", (self.id,)
        )
        for sid in sport_ids:
            execute_db(
                "INSERT OR IGNORE INTO user_sport_preferences (user_id, sport_id) VALUES (?, ?)",
                (self.id, sid)
            )

    # ── Serialise ─────────────────────────────────────────────────────────────
    def to_dict(self, safe: bool = True) -> dict:
        """
        Return a dict representation.
        safe=True omits the password hash.
        """
        data = {
            'id':             self.id,
            'first_name':     self.first_name,
            'last_name':      self.last_name,
            'full_name':      self.full_name,
            'initials':       self.initials,
            'email':          self.email,
            'phone':          self.phone,
            'dob':            self.dob,
            'gender':         self.gender,
            'city':           self.city,
            'profile_pic':    self.profile_pic,
            'is_active':      self.is_active,
            'is_verified':    self.is_verified,
            'loyalty_points': self.loyalty_points,
            'created_at':     self.created_at,
        }
        if not safe:
            data['password_hash'] = self.password_hash
        return data

    def __repr__(self):
        return f"<User id={self.id} email={self.email}>"