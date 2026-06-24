"""
routes/court_routes.py
──────────────────────
Handles: sport listing, venue listing, court availability APIs.
All routes return JSON — consumed by booking flow JS and the location page.
"""

from flask import Blueprint, request, jsonify, render_template
from models.court   import Sport, Venue, Court
from models.booking import Booking
from utils.helper   import login_required
from datetime       import datetime, timedelta

court_bp = Blueprint('court', __name__)


# ── Sports ────────────────────────────────────────────────────────────────────
@court_bp.route('/sports', methods=['GET'])
def list_sports():
    """Return all active sports as JSON."""
    sports = Sport.get_all(active_only=True)
    return jsonify({'sports': [s.to_dict() for s in sports]})


@court_bp.route('/sports/<int:sport_id>', methods=['GET'])
def get_sport(sport_id: int):
    sport = Sport.find_by_id(sport_id)
    if not sport:
        return jsonify({'error': 'Sport not found.'}), 404
    return jsonify({'sport': sport.to_dict()})


# ── Venues ────────────────────────────────────────────────────────────────────
@court_bp.route('/venues', methods=['GET'])
def list_venues():
    """
    Return venues, optionally filtered by:
      ?sport_id=1   — only venues that have courts for this sport
      ?area=Anna+Nagar
      ?q=SportZone  — keyword search
    """
    sport_id = request.args.get('sport_id', type=int)
    area     = request.args.get('area', '').strip()
    keyword  = request.args.get('q', '').strip()

    if keyword:
        venues = Venue.search(keyword)
    elif area:
        venues = Venue.find_by_area(area)
    else:
        venues = Venue.get_all(active_only=True)

    # Filter to venues that actually have courts for the requested sport
    if sport_id:
        venues = [
            v for v in venues
            if Court.find_by_venue(v.id, sport_id)
        ]

    return jsonify({'venues': [v.to_dict() for v in venues]})


@court_bp.route('/venues/<int:venue_id>', methods=['GET'])
def get_venue(venue_id: int):
    venue = Venue.find_by_id(venue_id)
    if not venue:
        return jsonify({'error': 'Venue not found.'}), 404

    sport_id = request.args.get('sport_id', type=int)
    courts   = venue.get_courts(sport_id)
    data     = venue.to_dict()
    data['courts'] = [c.to_dict() for c in courts]
    return jsonify({'venue': data})


# ── Courts ────────────────────────────────────────────────────────────────────
@court_bp.route('/venues/<int:venue_id>/courts', methods=['GET'])
def list_courts(venue_id: int):
    """
    List courts for a venue.
    Optional: ?sport_id=1  ?date=2025-06-15  ?start=07:00  ?duration=1
    """
    sport_id     = request.args.get('sport_id', type=int)
    booking_date = request.args.get('date', '')
    start_time   = request.args.get('start', '')
    duration     = request.args.get('duration', 1.0, type=float)

    courts = Court.find_by_venue(venue_id, sport_id)

    result = []
    for court in courts:
        court_dict = court.to_dict()

        # If date + time provided, check availability
        if booking_date and start_time:
            start_dt = datetime.strptime(
                f"{booking_date} {start_time}", "%Y-%m-%d %H:%M"
            )
            end_time = (start_dt + timedelta(hours=duration)).strftime("%H:%M")
            court_dict['available'] = court.is_available(booking_date, start_time, end_time)
        else:
            court_dict['available'] = True     # unknown without date/time

        court_dict['price_for_duration'] = court.calculate_price(duration)
        result.append(court_dict)

    return jsonify({'courts': result})


@court_bp.route('/courts/<int:court_id>', methods=['GET'])
def get_court(court_id: int):
    court = Court.find_by_id(court_id)
    if not court:
        return jsonify({'error': 'Court not found.'}), 404
    return jsonify({'court': court.to_dict()})


# ── Availability grid — booked slots for a court on a date ───────────────────
@court_bp.route('/courts/<int:court_id>/availability', methods=['GET'])
@login_required
def court_availability(court_id: int):
    """
    Return all booked slots for a court on a given date.
    Useful for rendering a visual availability grid on the front-end.
    ?date=2025-06-15
    """
    booking_date = request.args.get('date', '')
    if not booking_date:
        return jsonify({'error': 'date parameter required.'}), 400

    court = Court.find_by_id(court_id)
    if not court:
        return jsonify({'error': 'Court not found.'}), 404

    bookings = Booking.get_by_court_and_date(court_id, booking_date)
    booked_slots = [
        {'start': b.start_time, 'end': b.end_time, 'status': b.status}
        for b in bookings
    ]

    return jsonify({
        'court_id':    court_id,
        'date':        booking_date,
        'booked_slots': booked_slots
    })


# ── Multi-venue availability check for a sport + date + time ─────────────────
@court_bp.route('/available', methods=['GET'])
@login_required
def find_available_courts():
    """
    Find all courts available for a sport on a given date + time window.
    ?sport_id=1 &date=2025-06-15 &start=07:00 &duration=1
    """
    sport_id     = request.args.get('sport_id', type=int)
    booking_date = request.args.get('date', '')
    start_time   = request.args.get('start', '')
    duration     = request.args.get('duration', 1.0, type=float)

    if not all([sport_id, booking_date, start_time]):
        return jsonify({'error': 'sport_id, date and start are required.'}), 400

    start_dt = datetime.strptime(f"{booking_date} {start_time}", "%Y-%m-%d %H:%M")
    end_time  = (start_dt + timedelta(hours=duration)).strftime("%H:%M")

    venues  = Venue.get_all(active_only=True)
    results = []
    for venue in venues:
        available = Court.get_available(sport_id, venue.id,
                                        booking_date, start_time, end_time)
        if available:
            venue_data             = venue.to_dict()
            venue_data['courts']   = [c.to_dict() for c in available]
            venue_data['min_price']= min(c.price_per_hour for c in available)
            results.append(venue_data)

    return jsonify({'available_venues': results, 'count': len(results)})