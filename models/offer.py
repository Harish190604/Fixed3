"""
models/offer.py
───────────────
Offer / coupon model with:
  • apply_to_amount()  — calculate discount
  • validate()         — check eligibility for a user + amount
  • record_usage()     — mark the coupon as used after payment

OfferUsage — lightweight join-table model.
"""

from datetime import datetime
from database.db import query_db, execute_db, row_to_dict


class Offer:
    # Discount type constants
    FLAT    = 'flat'
    PERCENT = 'percent'

    # ── Constructor ───────────────────────────────────────────────────────────
    def __init__(self, row: dict):
        self.id             = row.get('id')
        self.code           = (row.get('code') or '').upper()
        self.title          = row.get('title', '')
        self.description    = row.get('description', '')
        self.discount_type  = row.get('discount_type', self.FLAT)
        self.discount_value = float(row.get('discount_value', 0.0))
        self.min_order_amt  = float(row.get('min_order_amt', 0.0))
        self.max_discount   = row.get('max_discount')            # None = no cap
        self.usage_limit    = int(row.get('usage_limit', 1))     # per user
        self.total_uses     = int(row.get('total_uses', 0))
        self.valid_from     = row.get('valid_from', '')
        self.valid_until    = row.get('valid_until', '')
        self.is_active      = bool(row.get('is_active', 1))
        self.created_at     = row.get('created_at')

    # ── Read ──────────────────────────────────────────────────────────────────
    @classmethod
    def find_by_id(cls, offer_id: int) -> 'Offer | None':
        row = query_db("SELECT * FROM offers WHERE id = ?", (offer_id,), one=True)
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def find_by_code(cls, code: str) -> 'Offer | None':
        row = query_db(
            "SELECT * FROM offers WHERE code = ? AND is_active = 1",
            (code.strip().upper(),), one=True
        )
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def get_all_active(cls) -> list['Offer']:
        today = datetime.utcnow().strftime('%Y-%m-%d')
        rows  = query_db(
            """SELECT * FROM offers
               WHERE is_active  = 1
               AND   valid_from  <= ?
               AND   valid_until >= ?
               ORDER BY discount_value DESC""",
            (today, today)
        )
        return [cls(row_to_dict(r)) for r in rows]

    # ── Validation ────────────────────────────────────────────────────────────
    def is_currently_valid(self) -> bool:
        """Check date window and active flag."""
        if not self.is_active:
            return False
        today = datetime.utcnow().strftime('%Y-%m-%d')
        return self.valid_from <= today <= self.valid_until

    def user_usage_count(self, user_id: int) -> int:
        """How many times has this user already used this coupon?"""
        row = query_db(
            "SELECT COUNT(*) AS cnt FROM offer_usage WHERE offer_id = ? AND user_id = ?",
            (self.id, user_id), one=True
        )
        return row['cnt'] if row else 0

    def validate(self, user_id: int, order_amount: float) -> dict:
        """
        Full eligibility check.
        Returns:
            {'valid': True,  'discount': float, 'message': str}
            {'valid': False, 'discount': 0.0,   'message': str}
        """
        if not self.is_currently_valid():
            return {'valid': False, 'discount': 0.0,
                    'message': 'This coupon has expired or is no longer active.'}

        if order_amount < self.min_order_amt:
            return {'valid': False, 'discount': 0.0,
                    'message': f'Minimum order amount of ₹{self.min_order_amt:.0f} required.'}

        if self.user_usage_count(user_id) >= self.usage_limit:
            return {'valid': False, 'discount': 0.0,
                    'message': 'You have already used this coupon.'}

        discount = self.apply_to_amount(order_amount)
        return {
            'valid':    True,
            'discount': discount,
            'message':  f'{self.title} applied! You save ₹{discount:.0f}.',
        }

    # ── Discount calculation ──────────────────────────────────────────────────
    def apply_to_amount(self, amount: float) -> float:
        """
        Calculate the discount amount for a given order total.
        Respects max_discount cap for percentage discounts.
        """
        if self.discount_type == self.PERCENT:
            raw = round(amount * self.discount_value / 100, 2)
            if self.max_discount is not None:
                raw = min(raw, float(self.max_discount))
            return raw
        else:   # FLAT
            return min(float(self.discount_value), amount)

    # ── Record usage ──────────────────────────────────────────────────────────
    def record_usage(self, user_id: int, booking_id: int = None) -> None:
        """
        Persist that a user has redeemed this coupon.
        Increments the global total_uses counter.
        """
        now = datetime.utcnow().isoformat()
        execute_db(
            """INSERT OR IGNORE INTO offer_usage (offer_id, user_id, booking_id, used_at)
               VALUES (?,?,?,?)""",
            (self.id, user_id, booking_id, now)
        )
        execute_db(
            "UPDATE offers SET total_uses = total_uses + 1 WHERE id = ?",
            (self.id,)
        )
        self.total_uses += 1

    # ── Serialise ─────────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            'id':             self.id,
            'code':           self.code,
            'title':          self.title,
            'description':    self.description,
            'discount_type':  self.discount_type,
            'discount_value': self.discount_value,
            'min_order_amt':  self.min_order_amt,
            'max_discount':   self.max_discount,
            'usage_limit':    self.usage_limit,
            'total_uses':     self.total_uses,
            'valid_from':     self.valid_from,
            'valid_until':    self.valid_until,
            'is_active':      self.is_active,
        }

    def __repr__(self):
        return f"<Offer code={self.code} type={self.discount_type} value={self.discount_value}>"


# ═══════════════════════════════════════════════════════════════════
# OFFER USAGE  (join table model)
# ═══════════════════════════════════════════════════════════════════
class OfferUsage:
    def __init__(self, row: dict):
        self.id         = row.get('id')
        self.offer_id   = row.get('offer_id')
        self.user_id    = row.get('user_id')
        self.booking_id = row.get('booking_id')
        self.used_at    = row.get('used_at')

    @classmethod
    def get_by_user(cls, user_id: int) -> list['OfferUsage']:
        rows = query_db(
            "SELECT * FROM offer_usage WHERE user_id = ? ORDER BY used_at DESC",
            (user_id,)
        )
        return [cls(row_to_dict(r)) for r in rows]

    @classmethod
    def get_by_offer(cls, offer_id: int) -> list['OfferUsage']:
        rows = query_db(
            "SELECT * FROM offer_usage WHERE offer_id = ? ORDER BY used_at DESC",
            (offer_id,)
        )
        return [cls(row_to_dict(r)) for r in rows]

    def to_dict(self) -> dict:
        return {
            'id':         self.id,
            'offer_id':   self.offer_id,
            'user_id':    self.user_id,
            'booking_id': self.booking_id,
            'used_at':    self.used_at,
        }

    def __repr__(self):
        return f"<OfferUsage offer_id={self.offer_id} user_id={self.user_id}>"