"""
routes/payment_routes.py
────────────────────────
Full Razorpay payment flow:
  1. /checkout          — render payment page, create Razorpay order
  2. /verify            — verify signature after Razorpay callback
  3. /failed            — handle payment failure
  4. /refund/<id>       — admin / user refund trigger
"""

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, session, flash,
    jsonify, current_app
)
from models.booking import Booking
from models.payment import Payment
from models.offer   import Offer
from models.user    import User
from utils.helper   import login_required, send_booking_confirmation_email
from utils.offers import (
    calculate_daily_offer_discount,
    get_today_offer,
    validate_first_booking_coupon,
    FIRST_BOOKING_COUPON,
)

payment_bp = Blueprint('payment', __name__)


def _mask_razorpay_key(key_id: str) -> str:
    key_id = (key_id or '').strip()
    if len(key_id) <= 12:
        return key_id or 'not configured'
    return f"{key_id[:12]}...{key_id[-4:]}"


# ── Step 1 — Render checkout & create Razorpay order ─────────────────────────
@payment_bp.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    booking_id = session.get('current_booking_id')
    if not booking_id:
        flash('No active booking found. Please start over.', 'danger')
        return redirect(url_for('booking.select_sport'))

    booking = Booking.find_by_id(booking_id)
    if not booking or booking.user_id != session['user_id']:
        flash('Booking not found.', 'danger')
        return redirect(url_for('booking.select_sport'))

    detail       = booking.get_full_detail()
    subtotal     = round(detail.get('price_per_hour', 150) * booking.duration_hours, 2)
    platform_fee = current_app.config.get('PLATFORM_FEE_INR', 10)
    from utils.offers import is_slot_in_offer_window, calculate_slot_offer_discount
    today_offer = is_slot_in_offer_window(booking.booking_date, booking.start_time)
    offer_discount = calculate_slot_offer_discount(subtotal, booking.booking_date, booking.start_time)
    coupon_discount = 0.0
    coupon_code  = session.get('applied_coupon')

    if request.method == 'POST':
        coupon_code = request.form.get('coupon_code', '').strip().upper()
        if coupon_code:
            result = validate_first_booking_coupon(session['user_id'], coupon_code, subtotal - offer_discount)
            if result['valid']:
                coupon_discount = result['discount']
                session['applied_coupon'] = FIRST_BOOKING_COUPON
                flash(result['message'], 'success')
            else:
                session.pop('applied_coupon', None)
                coupon_code = None
                flash(result['message'], 'warning')
        else:
            session.pop('applied_coupon', None)
            coupon_code = None

    if coupon_code:
        result = validate_first_booking_coupon(session['user_id'], coupon_code, subtotal - offer_discount)
        if result['valid']:
            coupon_code = result['code']
            coupon_discount = result['discount']
            session['applied_coupon'] = coupon_code
        else:
            session.pop('applied_coupon', None)
            coupon_code = None
            coupon_discount = 0.0

    discount = round(offer_discount + coupon_discount, 2)
    total = round(subtotal - discount + platform_fee, 2)

    # Create Razorpay order
    try:
        order_data = Payment.create_razorpay_order(
            booking_id   = booking.id,
            user_id      = session['user_id'],
            subtotal     = subtotal,
            platform_fee = platform_fee,
            discount     = discount,
            coupon_code  = coupon_code
        )
    except Exception as e:
        error_message = str(e)
        if 'authentication failed' in error_message.lower():
            error_message = (
                'Razorpay rejected the configured key pair. Copy a fresh KEY_ID and '
                'KEY_SECRET from the same Razorpay Dashboard mode, update .env, then restart Flask.'
            )
        return render_template(
            'payment_setup_error.html',
            booking=detail,
            subtotal=subtotal,
            platform_fee=platform_fee,
            discount=discount,
            offer_discount=offer_discount,
            coupon_discount=coupon_discount,
            total=total,
            coupon_code=coupon_code,
            today_offer=today_offer,
            error_message=error_message,
            razorpay_key_id=_mask_razorpay_key(current_app.config.get('RAZORPAY_KEY_ID', '')),
        ), 503

    # Get user details for prefill
    user = User.find_by_id(session['user_id'])

    return render_template(
        'payment.html',
        booking          = detail,
        subtotal         = subtotal,
        platform_fee     = platform_fee,
        discount         = discount,
        offer_discount   = offer_discount,
        coupon_discount  = coupon_discount,
        total            = total,
        coupon_code      = coupon_code,
        today_offer      = today_offer,
        razorpay_order_id= order_data['razorpay_order_id'],
        razorpay_key_id  = order_data['razorpay_key_id'],
        amount_paise     = order_data['amount_paise'],
        currency         = order_data['currency'],
        user_name        = user.full_name  if user else '',
        user_email       = user.email      if user else '',
        user_phone       = user.phone      if user else '',
    )


# ── Step 2 — Verify payment after Razorpay callback ──────────────────────────
@payment_bp.route('/verify', methods=['POST'])
@login_required
def verify_payment():
    """
    Called by the front-end Razorpay handler after the user completes payment.
    Expects JSON: { razorpay_order_id, razorpay_payment_id, razorpay_signature }
    """
    data = request.get_json() or request.form

    order_id   = data.get('razorpay_order_id',   '')
    payment_id = data.get('razorpay_payment_id',  '')
    signature  = data.get('razorpay_signature',   '')

    if not all([order_id, payment_id, signature]):
        return jsonify({'success': False,
                        'message': 'Missing payment parameters.'}), 400

    payment_method = data.get('payment_method', 'razorpay')
    payment        = Payment.mark_paid(order_id, payment_id,
                                       signature, payment_method)

    if not payment:
        return jsonify({'success': False,
                        'message': 'Payment verification failed. Please contact support.'}), 400

    # Award loyalty points
    user = User.find_by_id(session['user_id'])
    if user:
        pts_per_100 = current_app.config.get('LOYALTY_POINTS_PER_100_INR', 10)
        earned      = user.add_loyalty_points(payment.amount, pts_per_100)
    else:
        earned = 0

    session.pop('applied_coupon', None)

    # Send confirmation email
    booking = Booking.find_by_id(payment.booking_id)
    if booking and user:
        try:
            send_booking_confirmation_email(
                user    = user,
                booking = booking.get_full_detail(),
                payment = payment.to_dict()
            )
        except Exception:
            pass    # don't fail on email error

    return jsonify({
        'success':         True,
        'message':         'Payment successful!',
        'booking_ref':     booking.booking_ref if booking else '',
        'loyalty_earned':  earned,
        'redirect_url':    url_for(
            'booking.confirmation',
            booking_ref = booking.booking_ref
        ) if booking else url_for('index')
    })


# ── Step 3 — Payment failed ───────────────────────────────────────────────────
@payment_bp.route('/failed', methods=['POST'])
@login_required
def payment_failed():
    """
    Called by the front-end when the user dismisses or the payment fails.
    """
    data     = request.get_json() or request.form
    order_id = data.get('razorpay_order_id', '')
    reason   = data.get('reason', 'Unknown error')

    if order_id:
        Payment.mark_failed(order_id)

    return jsonify({
        'success': False,
        'message': f'Payment failed: {reason}. Your booking has been cancelled.'
    })


# ── Apply coupon code (AJAX) ──────────────────────────────────────────────────
@payment_bp.route('/apply-coupon', methods=['POST'])
@login_required
def apply_coupon():
    data         = request.get_json() or request.form
    code         = (data.get('code') or '').strip().upper()
    order_amount = float(data.get('amount', 0))

    if not code:
        return jsonify({'valid': False, 'message': 'Please enter a coupon code.'})

    offer = Offer.find_by_code(code)
    if code == FIRST_BOOKING_COUPON:
        result = validate_first_booking_coupon(session['user_id'], code, order_amount)
        if result['valid']:
            session['applied_coupon'] = code
        return jsonify(result)

    if not offer:
        return jsonify({'valid': False, 'message': 'Invalid coupon code.'})
    result = offer.validate(session['user_id'], order_amount)

    if result['valid']:
        session['applied_coupon']   = code
        session['applied_discount'] = result['discount']

    return jsonify(result)


# ── Payment history (user) ────────────────────────────────────────────────────
@payment_bp.route('/history', methods=['GET'])
@login_required
def payment_history():
    payments = Payment.get_by_user(session['user_id'])
    return jsonify({'payments': [p.to_dict() for p in payments]})


# ── Refund a booking (user-triggered via cancellation) ───────────────────────
@payment_bp.route('/refund/<int:booking_id>', methods=['POST'])
@login_required
def refund_booking(booking_id: int):
    booking = Booking.find_by_id(booking_id)
    if not booking or booking.user_id != session['user_id']:
        return jsonify({'success': False, 'message': 'Booking not found.'}), 404

    payment = Payment.find_by_booking(booking_id)
    if not payment or payment.status != Payment.PAID:
        return jsonify({'success': False, 'message': 'No paid payment found for this booking.'})

    cancel_hours = current_app.config.get('BOOKING_CANCELLATION_HOURS', 2)
    if not booking.can_cancel(cancel_hours):
        return jsonify({'success': False,
                        'message': f'Cancellations must be made at least '
                                   f'{cancel_hours} hours before your session.'})

    try:
        refund = payment.initiate_refund()
        return jsonify({
            'success':   True,
            'message':   'Refund initiated. Amount will be credited in 3–5 business days.',
            'refund_id': refund.get('id', '')
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500
