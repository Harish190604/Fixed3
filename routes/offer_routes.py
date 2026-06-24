"""
routes/offer_routes.py
──────────────────────
Handles: listing active offers, validating coupon codes.
"""

from flask import Blueprint, request, jsonify, render_template
from models.offer import Offer
from utils.helper import login_required

offer_bp = Blueprint('offer', __name__)


# ── List all active offers ────────────────────────────────────────────────────
@offer_bp.route('/', methods=['GET'])
def list_offers():
    """Return all currently active offers as JSON."""
    offers = Offer.get_all_active()
    return jsonify({'offers': [o.to_dict() for o in offers]})


# ── Validate / preview a coupon code ─────────────────────────────────────────
@offer_bp.route('/validate', methods=['POST'])
@login_required
def validate_coupon():
    """
    Validate a coupon code for the logged-in user and a given order amount.
    Body (JSON or form): { "code": "COURTFIRST", "amount": 150.0 }
    Returns: { valid, discount, message }
    """
    data         = request.get_json() or request.form
    code         = (data.get('code') or '').strip().upper()
    order_amount = float(data.get('amount', 0))

    if not code:
        return jsonify({'valid': False, 'message': 'Please enter a coupon code.'})

    if order_amount <= 0:
        return jsonify({'valid': False, 'message': 'Invalid order amount.'})

    offer = Offer.find_by_code(code)
    if not offer:
        return jsonify({'valid': False, 'message': 'Coupon code not found.'})

    from flask import session
    result = offer.validate(session['user_id'], order_amount)
    return jsonify(result)


# ── Get single offer details ──────────────────────────────────────────────────
@offer_bp.route('/<int:offer_id>', methods=['GET'])
def get_offer(offer_id: int):
    offer = Offer.find_by_id(offer_id)
    if not offer:
        return jsonify({'error': 'Offer not found.'}), 404
    return jsonify({'offer': offer.to_dict()})