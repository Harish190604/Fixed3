import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app import create_app
from models.payment import Payment


def main():
    app = create_app()
    with app.app_context():
        key_id = app.config.get("RAZORPAY_KEY_ID", "")
        key_secret = app.config.get("RAZORPAY_KEY_SECRET", "")
        masked_key = f"{key_id[:12]}...{key_id[-4:]}" if len(key_id) > 16 else "<missing>"
        print(f"Key ID: {masked_key}")
        print(f"Secret configured: {'yes' if key_secret else 'no'}")
        print(f"Secret length: {len(key_secret)}")

        client = Payment._get_razorpay_client()
        print(f"Ignores system proxy: {client.session.trust_env is False}")

        order = client.order.create({
            "amount": 100,
            "currency": app.config.get("RAZORPAY_CURRENCY", "INR"),
            "receipt": "credential_check",
            "notes": {"purpose": "credential_check"},
        })
        print(f"Razorpay order created: {order['id']}")
        print("Razorpay credentials are valid.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Razorpay check failed: {exc}")
        if "authentication failed" in str(exc).lower():
            print("Fix: copy a fresh KEY_ID and KEY_SECRET from the same Razorpay Dashboard mode into .env, then restart Flask.")
        raise SystemExit(1)
