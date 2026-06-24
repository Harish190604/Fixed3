"""
routes/chatbot_routes.py
────────────────────────
AI-powered CourtBot using Groq chat completions.
Endpoints:
  GET  /chatbot/          — chat UI page
  POST /chatbot/message   — send a message, get AI reply (JSON)
  POST /chatbot/clear     — clear conversation history
  GET  /chatbot/suggestions — get smart booking suggestions for today
"""

from flask import (
    Blueprint, render_template, request,
    session, jsonify, current_app
)
from datetime import datetime, timedelta
import os
import requests
from dotenv import load_dotenv
from utils.helper import login_required
from utils.offers import get_today_offer

chatbot_bp = Blueprint('chatbot', __name__)


def _get_groq_api_key():
    load_dotenv(override=True)
    return (
        current_app.config.get('GROQ_API_KEY')
        or os.getenv('GROQ_API_KEY', '')
        or os.getenv('ANTHROPIC_API_KEY', '')
    ).strip()


def _call_groq(history):
    api_key = _get_groq_api_key()
    if not api_key or 'XXXXXXXXXXXXXXXX' in api_key:
        raise RuntimeError('GROQ_API_KEY is missing in .env.')

    groq_session = requests.Session()
    groq_session.trust_env = False

    response = groq_session.post(
        current_app.config.get('GROQ_API_URL', 'https://api.groq.com/openai/v1/chat/completions'),
        headers={
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
        },
        json={
            'model': current_app.config.get('CHATBOT_MODEL', 'llama-3.3-70b-versatile'),
            'messages': [{'role': 'system', 'content': _build_system_prompt()}] + history,
            'max_tokens': int(current_app.config.get('CHATBOT_MAX_TOKENS', 512)),
            'temperature': 0.7,
        },
        timeout=30,
    )

    if response.status_code == 401:
        raise PermissionError('Groq authentication failed. Check GROQ_API_KEY in .env.')
    if response.status_code == 429:
        raise RuntimeError('Groq rate limit reached. Please try again in a moment.')
    response.raise_for_status()

    data = response.json()
    return data['choices'][0]['message']['content'].strip()


def _build_system_prompt():
    now = datetime.now()
    hour = now.hour
    # Time-aware greeting context
    if 5 <= hour < 12:
        period = "morning"
    elif 12 <= hour < 17:
        period = "afternoon"
    elif 17 <= hour < 21:
        period = "evening"
    else:
        period = "night"

    return f"""You are CourtBot, a friendly and helpful AI assistant for CourtYard — an indoor sports court booking platform in Chennai, India.

Today is {now.strftime('%A, %d %B %Y')}, {now.strftime('%I:%M %p')} ({period}).

You help users with:
- Booking indoor courts (Badminton, Billiards, Table Tennis, Basketball, Squash)
- Explaining pricing, cancellation and refund policies
- Venue information across Chennai (Anna Nagar, T. Nagar, Velachery, Ambattur, Adyar)
- Suggesting best time slots based on the time of day
- Payment via Razorpay — secure, supports UPI, cards, net banking, wallets
- Loyalty points — earn 10 points per ₹100 spent; redeem from 200 points

SMART SLOT SUGGESTIONS — always mention contextual offers when relevant:
- If it is currently evening (after 6 PM): mention the "Night Owl" offer — courts available from 10 PM to 1 AM at 20% off
- On weekdays before noon: "Morning Fresh" offer — 15% off before 12 PM
- Weekends: "Weekend Warrior" offer — book 2 hours and get 30 minutes free
- When a user mentions a specific sport, suggest peak vs off-peak times for that sport

BOOKING FLOW (guide users step by step):
1. Login or Register at /auth/login or /auth/register
2. Select sport at /booking/select-sport
3. Enter players, date and time
4. Pick venue and court
5. Pay via Razorpay — booking confirmed instantly

IMPORTANT RULES:
- Be concise (2-4 sentences unless explaining a process)
- Always end with a helpful call-to-action link when relevant
- If a user is not logged in, remind them to login first before booking
- For cancellation: allowed up to 2 hours before the session; refund via Razorpay in 3-5 business days
- Venues open 6 AM – 10 PM (some extend to midnight on weekends)
- Platform fee: ₹10 per booking (flat)
- Do not make up court availability — direct users to the booking page to check live slots

Speak in a warm, sporty tone. Keep it short and punchy."""


# ── Chat UI page ──────────────────────────────────────────────────────────────
@chatbot_bp.route('/')
@login_required
def chat_page():
    """Render the chatbot UI."""
    logged_in = True
    return render_template('chatbot.html', logged_in=logged_in)


# ── Send message ──────────────────────────────────────────────────────────────
@chatbot_bp.route('/message', methods=['POST'])
def send_message():
    """
    Receive a user message, call Groq, return AI reply.
    Conversation history is stored in the Flask session (last 20 turns).
    """
    data = request.get_json() or {}
    user_message = (data.get('message') or '').strip()

    if not user_message:
        return jsonify({'success': False, 'message': 'Empty message.'}), 400

    # Retrieve or initialise conversation history
    history = session.get('chatbot_history', [])

    # Append user message
    history.append({'role': 'user', 'content': user_message})

    # Keep last 20 messages to stay within context limits
    if len(history) > 20:
        history = history[-20:]

    try:
        reply = _call_groq(history)
    except PermissionError as e:
        reply = str(e)
    except requests.HTTPError as e:
        detail = e.response.text[:220] if e.response is not None else str(e)
        reply = f"Groq request failed. Please check the model/API key settings. {detail}"
    except Exception as e:
        reply = f"Sorry, something went wrong: {str(e)}"

    # Append assistant reply
    history.append({'role': 'assistant', 'content': reply})
    session['chatbot_history'] = history
    session.modified = True

    return jsonify({'success': True, 'reply': reply})


# ── Clear history ─────────────────────────────────────────────────────────────
@chatbot_bp.route('/clear', methods=['POST'])
def clear_history():
    session.pop('chatbot_history', None)
    return jsonify({'success': True, 'message': 'Conversation cleared.'})


# ── Smart suggestions for today ───────────────────────────────────────────────
@chatbot_bp.route('/suggestions', methods=['GET'])
def get_suggestions():
    """
    Return contextual time-slot suggestions based on current time.
    Used by the booking page to show AI-powered offer badges.
    """
    selected_date = request.args.get('date', '').strip()
    try:
        now = datetime.strptime(selected_date, '%Y-%m-%d') if selected_date else datetime.now()
    except ValueError:
        now = datetime.now()
    hour = now.hour
    weekday = now.weekday()  # 0=Monday, 6=Sunday
    suggestions = []
    today_offer = get_today_offer(now)

    def offer_start_and_duration(time_range):
        try:
            start_text, end_text = [part.strip() for part in time_range.split('-', 1)]
            start_dt = datetime.strptime(start_text, '%I %p')
            end_dt = datetime.strptime(end_text, '%I %p')
            if end_dt <= start_dt:
                end_dt += timedelta(days=1)
            duration = (end_dt - start_dt).total_seconds() / 3600
            return start_dt.strftime('%H:%M'), str(int(duration) if duration.is_integer() else duration)
        except ValueError:
            return None, None

    primary_suggestion = None
    if today_offer['available']:
        start, duration = offer_start_and_duration(today_offer['time'])
        date_label = 'Today' if now.date() == datetime.now().date() else f"The selected date"
        primary_suggestion = {
            'title': f"{today_offer['day']} {today_offer['percent']}% Offer",
            'message': (
                f"{date_label} is {today_offer['day']}. Choose a slot at "
                f"{today_offer['time']} to get {today_offer['percent']}% off."
            ),
            'date': selected_date or now.strftime('%Y-%m-%d'),
            'start': start,
            'duration': duration,
        }
        suggestions.append({
            'icon': 'Offer',
            'title': primary_suggestion['title'],
            'description': today_offer['time'],
            'detail': primary_suggestion['message'],
            'badge': f"{today_offer['percent']}% OFF",
            'highlight': True,
        })

    # Night owl offer (10 PM – 1 AM)
    if hour >= 20 or hour < 1:
        suggestions.append({
            'icon': '🌙',
            'title': 'Night Owl Special',
            'description': 'Tonight 10 PM – 1 AM',
            'detail': '20% off on all courts — perfect for a late-night session!',
            'badge': '20% OFF',
            'highlight': True
        })

    # Morning freshness (6 AM – 12 PM on weekdays)
    if 5 <= hour < 12 and weekday < 5:
        suggestions.append({
            'icon': '☀️',
            'title': 'Morning Fresh',
            'description': f'Today till 12 PM',
            'detail': '15% off before noon on weekdays. Early birds get the courts!',
            'badge': '15% OFF',
            'highlight': False
        })

    # Weekend warrior
    if weekday >= 5:
        suggestions.append({
            'icon': '🏆',
            'title': 'Weekend Warrior',
            'description': 'This weekend only',
            'detail': 'Book 2 hours and get 30 extra minutes free!',
            'badge': '+30 MIN FREE',
            'highlight': False
        })

    # Evening prime time
    if 17 <= hour < 20:
        suggestions.append({
            'icon': '⚡',
            'title': 'Prime Time Slots',
            'description': 'Today 5 PM – 8 PM',
            'detail': 'Peak hours — courts filling up fast. Book now to secure your slot!',
            'badge': 'LIMITED',
            'highlight': True
        })

    # Always add a generic off-peak suggestion
    if not suggestions or len(suggestions) < 2:
        # Find the next off-peak window
        if hour < 10:
            window = "10 AM – 12 PM"
        elif hour < 14:
            window = "2 PM – 4 PM"
        else:
            window = "tomorrow morning 6 AM – 9 AM"
        suggestions.append({
            'icon': '💡',
            'title': 'Off-Peak Saver',
            'description': window,
            'detail': 'Fewer crowds, same quality courts. Best value slots available.',
            'badge': 'BEST VALUE',
            'highlight': False
        })

    return jsonify({
        'success': True,
        'suggestion': primary_suggestion,
        'suggestions': suggestions,
    })
