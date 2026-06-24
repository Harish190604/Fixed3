"""
models/payment.py
─────────────────
Payment model with full Razorpay integration:
  • create_razorpay_order()  — call Razorpay API to create an order
  • verify_signature()       — validate webhook / callback HMAC signature
  • mark_paid()              — persist successful payment
  • initiate_refund()        — trigger Razorpay refund
"""

import hmac
import hashlib
import requests
from datetime import datetime
from flask import current_app
from database.db import query_db, execute_db, row_to_dict

try:
    import razorpay
except ImportError:
    razorpay = None     # allow import without the SDK installed in dev


class Payment:
    # Status constants
    PENDING  = 'pending'
    PAID     = 'paid'
    FAILED   = 'failed'
    REFUNDED = 'refunded'

    # ── Constructor ───────────────────────────────────────────────────────────
    def __init__(self, row: dict):
        self.id                  = row.get('id')
        self.booking_id          = row.get('booking_id')
        self.user_id             = row.get('user_id')
        self.razorpay_order_id   = row.get('razorpay_order_id')
        self.razorpay_payment_id = row.get('razorpay_payment_id')
        self.razorpay_signature  = row.get('razorpay_signature')
        self.amount              = float(row.get('amount', 0.0))
        self.subtotal            = float(row.get('subtotal', 0.0))
        self.platform_fee        = float(row.get('platform_fee', 10.0))
        self.discount            = float(row.get('discount', 0.0))
        self.coupon_code         = row.get('coupon_code')
        self.payment_method      = row.get('payment_method')
        self.status              = row.get('status', self.PENDING)
        self.paid_at             = row.get('paid_at')
        self.refunded_at         = row.get('refunded_at')
        self.created_at          = row.get('created_at')

    # ── Razorpay client ───────────────────────────────────────────────────────
    @staticmethod
    def _get_razorpay_client():
        """Return an authenticated Razorpay client using system SSL certs."""
        if razorpay is None:
            raise RuntimeError(
                "razorpay package not installed. Run: pip install razorpay"
            )

        # Clean keys — strip whitespace and any accidental quotes from .env
        key_id     = (current_app.config.get('RAZORPAY_KEY_ID') or '').strip().strip('"').strip("'")
        key_secret = (current_app.config.get('RAZORPAY_KEY_SECRET') or '').strip().strip('"').strip("'")

        if not key_id or not key_secret:
            raise RuntimeError(
                "RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET must be set in .env"
            )
        if not key_id.startswith(('rzp_test_', 'rzp_live_')):
            raise RuntimeError(
                "RAZORPAY_KEY_ID must start with rzp_test_ or rzp_live_. "
                "Copy it from your Razorpay Dashboard → Settings → API Keys."
            )

        client = razorpay.Client(auth=(key_id, key_secret))

        # Override the SDK's bundled CA with the system CA bundle.
        # Setting cert_path=True makes the underlying requests library use
        # the OS-level certificate store (works on Windows, Linux, macOS).
        # This avoids failures caused by an outdated bundled ca-bundle.crt.
        client.cert_path = True

        return client

    # ── Create Razorpay order ─────────────────────────────────────────────────
    @classmethod
    def create_razorpay_order(cls,
                              booking_id:   int,
                              user_id:      int,
                              subtotal:     float,
                              platform_fee: float = 10.0,
                              discount:     float = 0.0,
                              coupon_code:  str   = None) -> dict:
        """
        1. Calculate total (subtotal - discount + platform_fee).
        2. Create a Razorpay order via the API.
        3. Persist a 'pending' payment row in the DB.
        4. Return a dict with order_id, amount, key_id for the front-end.

        Amount is sent to Razorpay in paise (INR x 100).
        """
        total_inr   = round(subtotal - discount + platform_fee, 2)
        total_paise = int(total_inr * 100)

        currency = current_app.config.get('RAZORPAY_CURRENCY', 'INR')
        client   = cls._get_razorpay_client()

        # Create order on Razorpay
        try:
            rz_order = client.order.create({
                'amount':   total_paise,
                'currency': currency,
                'receipt':  f"booking_{booking_id}",
                'notes': {
                    'booking_id':  str(booking_id),
                    'user_id':     str(user_id),
                    'coupon_code': coupon_code or '',
                }
            })
        except Exception as exc:
            message = str(exc).lower()
            if 'authentication' in message or '401' in message or 'unauthorized' in message:
                raise RuntimeError(
                    "Razorpay authentication failed. Your KEY_ID and KEY_SECRET "
                    "do not match. Go to Razorpay Dashboard → Settings → API Keys, "
                    "click \'Regenerate Test Key\', copy both keys fresh into .env, "
                    "and restart Flask."
                ) from exc
            if 'connection' in message or 'timeout' in message or 'ssl' in message:
                raise RuntimeError(
                    f"Could not reach Razorpay servers: {exc}. "
                    "Check your internet connection and firewall settings."
                ) from exc
            raise RuntimeError(f"Razorpay order creation failed: {exc}") from exc

        # Persist pending payment
        now = datetime.utcnow().isoformat()
        pid = execute_db(
            """INSERT INTO payments
               (booking_id, user_id, razorpay_order_id,
                amount, subtotal, platform_fee, discount, coupon_code,
                status, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (booking_id, user_id, rz_order['id'],
             total_inr, subtotal, platform_fee, discount, coupon_code,
             cls.PENDING, now)
        )

        return {
            'payment_db_id':     pid,
            'razorpay_order_id': rz_order['id'],
            'amount_paise':      total_paise,
            'amount_inr':        total_inr,
            'currency':          currency,
            'razorpay_key_id':   current_app.config['RAZORPAY_KEY_ID'],
        }

    # ── Verify Razorpay signature ─────────────────────────────────────────────
    @staticmethod
    def verify_signature(razorpay_order_id:   str,
                         razorpay_payment_id:  str,
                         razorpay_signature:   str) -> bool:
        """
        Verify HMAC-SHA256 signature from Razorpay callback / webhook.
        Returns True if the signature is valid.
        """
        key_secret = (current_app.config.get('RAZORPAY_KEY_SECRET') or '').strip()
        body       = f"{razorpay_order_id}|{razorpay_payment_id}"
        expected   = hmac.new(
            key_secret.encode('utf-8'),
            body.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, razorpay_signature)

    # ── Mark paid ─────────────────────────────────────────────────────────────
    @classmethod
    def mark_paid(cls,
                  razorpay_order_id:   str,
                  razorpay_payment_id:  str,
                  razorpay_signature:   str,
                  payment_method:       str = None) -> 'Payment | None':
        """
        Call after a successful Razorpay callback:
        1. Verify the signature.
        2. Update the payment row to 'paid'.
        3. Confirm the linked booking.
        4. Return the Payment object.
        """
        if not cls.verify_signature(razorpay_order_id,
                                    razorpay_payment_id,
                                    razorpay_signature):
            return None     # signature mismatch — reject

        now = datetime.utcnow().isoformat()
        execute_db(
            """UPDATE payments
               SET razorpay_payment_id = ?,
                   razorpay_signature  = ?,
                   payment_method      = ?,
                   status              = ?,
                   paid_at             = ?
               WHERE razorpay_order_id = ?""",
            (razorpay_payment_id, razorpay_signature,
             payment_method, cls.PAID, now,
             razorpay_order_id)
        )

        payment_row = query_db(
            "SELECT * FROM payments WHERE razorpay_order_id = ?",
            (razorpay_order_id,), one=True
        )
        if payment_row:
            execute_db(
                "UPDATE bookings SET status = 'confirmed', updated_at = ? WHERE id = ?",
                (now, payment_row['booking_id'])
            )
            return cls(row_to_dict(payment_row))
        return None

    # ── Mark failed ───────────────────────────────────────────────────────────
    @classmethod
    def mark_failed(cls, razorpay_order_id: str) -> None:
        """Record a failed payment (e.g. user dismissed checkout)."""
        execute_db(
            "UPDATE payments SET status = ? WHERE razorpay_order_id = ?",
            (cls.FAILED, razorpay_order_id)
        )

    # ── Initiate refund ───────────────────────────────────────────────────────
    def initiate_refund(self, amount_inr: float = None) -> dict:
        """
        Trigger a full or partial refund via Razorpay.
        amount_inr: None -> full refund; float -> partial refund.
        Returns the Razorpay refund response dict.
        """
        if self.status != self.PAID:
            raise ValueError("Only paid payments can be refunded.")

        refund_paise = int((amount_inr or self.amount) * 100)
        client       = self._get_razorpay_client()

        refund = client.payment.refund(
            self.razorpay_payment_id,
            {'amount': refund_paise}
        )

        now = datetime.utcnow().isoformat()
        execute_db(
            "UPDATE payments SET status = ?, refunded_at = ? WHERE id = ?",
            (self.REFUNDED, now, self.id)
        )
        self.status      = self.REFUNDED
        self.refunded_at = now

        execute_db(
            "UPDATE bookings SET status = 'cancelled', updated_at = ? WHERE id = ?",
            (now, self.booking_id)
        )
        return refund

    # ── Read ──────────────────────────────────────────────────────────────────
    @classmethod
    def find_by_id(cls, payment_id: int) -> 'Payment | None':
        row = query_db("SELECT * FROM payments WHERE id = ?", (payment_id,), one=True)
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def find_by_booking(cls, booking_id: int) -> 'Payment | None':
        row = query_db(
            "SELECT * FROM payments WHERE booking_id = ? ORDER BY created_at DESC",
            (booking_id,), one=True
        )
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def find_by_razorpay_order(cls, order_id: str) -> 'Payment | None':
        row = query_db(
            "SELECT * FROM payments WHERE razorpay_order_id = ?",
            (order_id,), one=True
        )
        return cls(row_to_dict(row)) if row else None

    @classmethod
    def get_by_user(cls, user_id: int) -> list:
        rows = query_db(
            "SELECT * FROM payments WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,)
        )
        return [cls(row_to_dict(r)) for r in rows]

    # ── Serialise ─────────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            'id':                   self.id,
            'booking_id':           self.booking_id,
            'user_id':              self.user_id,
            'razorpay_order_id':    self.razorpay_order_id,
            'razorpay_payment_id':  self.razorpay_payment_id,
            'amount':               self.amount,
            'subtotal':             self.subtotal,
            'platform_fee':         self.platform_fee,
            'discount':             self.discount,
            'coupon_code':          self.coupon_code,
            'payment_method':       self.payment_method,
            'status':               self.status,
            'paid_at':              self.paid_at,
            'refunded_at':          self.refunded_at,
            'created_at':           self.created_at,
        }

    def __repr__(self):
        return f"<Payment id={self.id} status={self.status} amount=Rs.{self.amount}>"
