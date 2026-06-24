"""
routes/booking_routes.py
────────────────────────
Handles: sport selection, booking details, available slots,
         booking creation, history, cancellation.
"""

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, session, flash, jsonify
)
from datetime import datetime, timedelta
from models.court   import Sport, Venue, Court
from models.booking import Booking
from models.payment import Payment
from utils.helper   import login_required, generate_time_slots

booking_bp = Blueprint('booking', __name__)


# ── Step 1 — Select sport ─────────────────────────────────────────────────────
@booking_bp.route('/select-sport', methods=['GET'])
@login_required
def select_sport():
    sports = Sport.get_all(active_only=True)
    return render_template('select_sport.html', sports=sports)


# ── Step 2 — Booking details (date, time, duration, players) ──────────────────
@booking_bp.route('/details', methods=['GET', 'POST'])
@login_required
def booking_details():
    sport_id = request.args.get('sport_id') or request.form.get('sport_id')
    if not sport_id:
        return redirect(url_for('booking.select_sport'))

    sport = Sport.find_by_id(int(sport_id))
    if not sport:
        flash('Sport not found.', 'danger')
        return redirect(url_for('booking.select_sport'))

    if request.method == 'GET':
        # Build next 30 days for date picker
        today     = datetime.utcnow().date()
        max_date  = today + timedelta(days=30)
        return render_template(
            'booking_details.html',
            sport    = sport,
            today    = today.isoformat(),
            max_date = max_date.isoformat()
        )

    # POST — save selection in session and go to location step
    session['booking_sport_id']      = int(sport_id)
    session['booking_sport_name']    = sport.name
    session['booking_sport_icon']    = sport.icon
    session['booking_date']          = request.form.get('booking_date')
    session['booking_start_time']    = request.form.get('start_time')
    session['booking_duration']      = float(request.form.get('duration', 1.0))
    session['booking_num_players']   = int(request.form.get('num_players', 2))
    session['booking_notes']         = request.form.get('notes', '')

    return redirect(url_for('booking.select_location'))


# ── API — available time slots for a sport on a date ─────────────────────────
@booking_bp.route('/api/slots', methods=['GET'])
@login_required
def available_slots():
    sport_id     = request.args.get('sport_id', type=int)
    venue_id     = request.args.get('venue_id', type=int)
    booking_date = request.args.get('date', '')
    duration     = request.args.get('duration', 1.0, type=float)

    if not all([sport_id, venue_id, booking_date]):
        return jsonify({'error': 'sport_id, venue_id and date are required.'}), 400

    courts = Court.find_by_venue(venue_id, sport_id)
    if not courts:
        return jsonify({'slots': [], 'message': 'No courts found for this sport at this venue.'})

    # Get venue open/close times
    venue  = Venue.find_by_id(venue_id)
    slots  = generate_time_slots(
        open_time  = venue.open_time  if venue else '06:00',
        close_time = venue.close_time if venue else '22:00',
        duration   = duration
    )

    # Mark a slot available if at least one court is free
    result = []
    for slot in slots:
        start = slot['start']
        end   = slot['end']
        free  = any(c.is_available(booking_date, start, end) for c in courts)
        result.append({**slot, 'available': free})

    return jsonify({'slots': result})


# ── Step 3 — Select location / venue ─────────────────────────────────────────────
@booking_bp.route('/location', methods=['GET', 'POST'])
@login_required
def select_location():
    if 'booking_sport_id' not in session:
        return redirect(url_for('booking.select_sport'))

    sport_id = session['booking_sport_id']
    sport    = Sport.find_by_id(sport_id)
    cities   = Venue.get_distinct_cities() if hasattr(Venue, 'get_distinct_cities') else []

    if request.method == 'GET':
        query = request.args.get('q', '').strip()
        if query:
            matched_venues       = Venue.search(query)
            sport_courts         = Court.find_by_sport(sport_id) if hasattr(Court, 'find_by_sport') else []
            venue_ids_with_sport = {c.venue_id for c in sport_courts}
            venues = [v for v in matched_venues if v.id in venue_ids_with_sport]
            return render_template('location.html',
                                   sport=sport, sport_id=sport_id,
                                   venues=venues, cities=cities,
                                   searched=True, query=query)

        return render_template('location.html',
                               sport=sport, sport_id=sport_id,
                               venues=None, cities=cities, searched=False, query='')

    action = request.form.get('action', '')

    if action == 'search':
        query = request.form.get('location_query', '').strip()
        if not query:
            return render_template('location.html',
                                   sport=sport, sport_id=sport_id,
                                   venues=[], cities=cities, searched=True,
                                   query=query, error='Please enter a city or area name.')
        return redirect(url_for('booking.select_location', q=query))

    if action == 'select':
        venue_id = request.form.get('venue_id', '')
        if not venue_id:
            flash('Please select a venue.', 'warning')
            return redirect(url_for('booking.select_location'))
        venue_id = int(venue_id)
        venue    = Venue.find_by_id(venue_id)
        session['booking_venue_id']   = venue_id
        session['booking_venue_name'] = venue.name if venue else ''
        return redirect(url_for('booking.select_court'))

    flash('Invalid action.', 'danger')
    return redirect(url_for('booking.select_location'))


# ── API — search venues ───────────────────────────────────────────────────────
@booking_bp.route('/api/venues', methods=['GET'])
@login_required
def search_venues():
    keyword  = request.args.get('q', '')
    area     = request.args.get('area', '')
    sport_id = request.args.get('sport_id', type=int)

    if keyword:
        venues = Venue.search(keyword)
    elif area:
        venues = Venue.find_by_area(area)
    else:
        venues = Venue.get_all()

    return jsonify({'venues': [v.to_dict() for v in venues]})


# ── Step 4 — Select court ─────────────────────────────────────────────────────
@booking_bp.route('/courts', methods=['GET', 'POST'])
@login_required
def select_court():
    required_context = [
        'booking_sport_id',
        'booking_date',
        'booking_start_time',
        'booking_duration',
    ]
    if not all(key in session for key in required_context):
        flash('Please complete the booking details first.', 'warning')
        return redirect(url_for('booking.select_sport'))

    venue_id_from_query = request.args.get('venue_id', type=int)
    if request.method == 'GET' and venue_id_from_query:
        venue = Venue.find_by_id(venue_id_from_query)
        if not venue:
            flash('Please select a valid venue.', 'warning')
            return redirect(url_for('booking.select_location'))
        session['booking_venue_id']   = venue_id_from_query
        session['booking_venue_name'] = venue.name

    if 'booking_venue_id' not in session:
        return redirect(url_for('booking.select_location'))

    sport_id     = session['booking_sport_id']
    venue_id     = session['booking_venue_id']
    booking_date = session['booking_date']
    start_time   = session['booking_start_time']
    duration     = session['booking_duration']

    # Calculate end time
    start_dt = datetime.strptime(f"{booking_date} {start_time}", "%Y-%m-%d %H:%M")
    end_dt   = start_dt + timedelta(hours=duration)
    end_time = end_dt.strftime("%H:%M")

    if request.method == 'GET':
        all_courts  = Court.find_by_venue(venue_id, sport_id)
        avail_ids   = {
            c.id for c in all_courts
            if c.is_available(booking_date, start_time, end_time)
        }
        return render_template(
            'courts.html',
            courts      = all_courts,
            avail_ids   = avail_ids,
            sport       = Sport.find_by_id(sport_id),
            venue       = Venue.find_by_id(venue_id),
            booking_date= booking_date,
            start_time  = start_time,
            end_time    = end_time,
            duration    = duration,
            suggestion  = None,
        )

    court_id = request.form.get('court_id', type=int)
    if not court_id:
        flash('Please select an available court.', 'warning')
        return redirect(url_for('booking.select_court'))

    session['booking_court_id']   = court_id
    session['booking_court_name'] = request.form.get('court_name', '')
    return redirect(url_for('booking.confirm_booking'))


# ── Step 5 — Confirm & create booking (before payment) ───────────────────────
@booking_bp.route('/confirm', methods=['GET', 'POST'])
@login_required
def confirm_booking():
    required = ['booking_sport_id','booking_venue_id',
                'booking_court_id','booking_date','booking_start_time']
    if not all(k in session for k in required):
        return redirect(url_for('booking.select_sport'))

    court = Court.find_by_id(session['booking_court_id'])
    sport = Sport.find_by_id(session['booking_sport_id'])
    venue = Venue.find_by_id(session['booking_venue_id'])

    duration    = session.get('booking_duration', 1.0)
    subtotal    = court.calculate_price(duration)
    platform_fee= 10.0
    total       = subtotal + platform_fee

    if request.method == 'GET':
        return render_template('review_booking.html',
                               court        = court,
                               sport        = sport,
                               venue        = venue,
                               booking_date = session['booking_date'],
                               start_time   = session['booking_start_time'],
                               duration     = duration,
                               num_players  = session.get('booking_num_players', 2),
                               subtotal     = subtotal,
                               platform_fee = platform_fee,
                               total        = total)

    # POST — create the booking record
    booking = Booking.create(
        user_id        = session['user_id'],
        court_id       = session['booking_court_id'],
        sport_id       = session['booking_sport_id'],
        venue_id       = session['booking_venue_id'],
        booking_date   = session['booking_date'],
        start_time     = session['booking_start_time'],
        duration_hours = duration,
        num_players    = session.get('booking_num_players', 2),
        notes          = session.get('booking_notes', '')
    )

    if not booking:
        flash('Sorry, that slot was just taken. Please choose another time.', 'danger')
        return redirect(url_for('booking.select_court'))

    session['current_booking_id'] = booking.id
    return redirect(url_for('payment.checkout'))


# ── API — bookings JSON ───────────────────────────────────────────────────────
@booking_bp.route('/api/my-bookings', methods=['GET'])
@login_required
def api_my_bookings():
    user_id  = session['user_id']
    status   = request.args.get('status')
    bookings = Booking.get_by_user(user_id, status)
    return jsonify({'bookings': [b.get_full_detail() for b in bookings]})


# ── Cancel booking ────────────────────────────────────────────────────────────
@booking_bp.route('/cancel/<int:booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id: int):
    booking = Booking.find_by_id(booking_id)

    if not booking:
        return jsonify({'success': False, 'message': 'Booking not found.'}), 404

    if booking.user_id != session['user_id']:
        return jsonify({'success': False, 'message': 'Unauthorised.'}), 403

    if booking.status in (Booking.COMPLETED, Booking.CANCELLED):
        return jsonify({'success': False,
                        'message': f'Cannot cancel a {booking.status} booking.'})

    from flask import current_app
    cancel_hours = current_app.config.get('BOOKING_CANCELLATION_HOURS', 2)

    if not booking.can_cancel(cancel_hours):
        return jsonify({'success': False,
                        'message': f'Cancellations must be made at least '
                                   f'{cancel_hours} hours before the session.'})

    # Trigger refund if payment exists
    payment = Payment.find_by_booking(booking_id)
    refund_status = 'no_payment'
    if payment and payment.status == Payment.PAID:
        try:
            payment.initiate_refund()
            refund_status = 'refunded'
        except Exception as e:
            refund_status = f'refund_failed: {str(e)}'
    else:
        booking.cancel()

    return jsonify({
        'success':       True,
        'message':       'Booking cancelled successfully.',
        'refund_status': refund_status
    })


# ── Confirmation page ─────────────────────────────────────────────────────────
@booking_bp.route('/confirmation/<booking_ref>')
@login_required
def confirmation(booking_ref: str):
    booking = Booking.find_by_ref(booking_ref)
    if not booking or booking.user_id != session['user_id']:
        flash('Booking not found.', 'danger')
        return redirect(url_for('index'))

    detail  = booking.get_full_detail()
    payment = Payment.find_by_booking(booking.id)

    # Clear booking session data
    for key in ['booking_sport_id','booking_sport_name','booking_sport_icon',
                'booking_date','booking_start_time','booking_duration',
                'booking_num_players','booking_notes','booking_venue_id',
                'booking_venue_name','booking_court_id','booking_court_name',
                'current_booking_id']:
        session.pop(key, None)

    return render_template('confirmation.html',
                           booking = detail,
                           payment = payment.to_dict() if payment else {})
