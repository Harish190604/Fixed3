import os
from datetime import timedelta
from dotenv import load_dotenv

# Load environment variables from .env file.
# override=True prevents stale Windows environment values from beating .env.
load_dotenv(override=True)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def clean_env(name: str, default: str = '') -> str:
    """Read a string env var and remove accidental wrapping quotes/spaces."""
    value = os.getenv(name, default)
    if value is None:
        return default
    return value.strip().strip('"').strip("'")


class Config:
    # ── Core ─────────────────────────────────────────────────────────────────
    SECRET_KEY              = os.getenv('SECRET_KEY', 'courtbook-secret-change-in-production')
    DEBUG                   = False
    TESTING                 = False
    # flask-debugtoolbar is incompatible with Flask 3.x — keep disabled always
    DEBUG_TB_ENABLED            = False
    DEBUG_TB_INTERCEPT_REDIRECTS = False

    # ── Database ─────────────────────────────────────────────────────────────
    _DATABASE_PATH          = os.getenv(
        'DATABASE_PATH',
        os.path.join(BASE_DIR, 'database', 'indoor_court.db')
    )
    DATABASE_PATH           = (
        _DATABASE_PATH
        if os.path.isabs(_DATABASE_PATH)
        else os.path.join(BASE_DIR, _DATABASE_PATH)
    )

    # ── Session ──────────────────────────────────────────────────────────────
    SESSION_TYPE            = 'filesystem'
    SESSION_PERMANENT       = True
    PERMANENT_SESSION_LIFETIME = timedelta(days=int(os.getenv('SESSION_DAYS', 7)))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    # ── File uploads ─────────────────────────────────────────────────────────
    UPLOAD_FOLDER           = os.path.join(BASE_DIR, 'static', 'images', 'uploads')
    MAX_CONTENT_LENGTH      = 5 * 1024 * 1024          # 5 MB max upload
    ALLOWED_EXTENSIONS      = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

    # ── Email (SMTP) ─────────────────────────────────────────────────────────
    MAIL_SERVER             = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    MAIL_PORT               = int(os.getenv('MAIL_PORT', 587))
    MAIL_USE_TLS            = os.getenv('MAIL_USE_TLS', 'True') == 'True'
    MAIL_USE_SSL            = os.getenv('MAIL_USE_SSL', 'False') == 'True'
    MAIL_USERNAME           = os.getenv('MAIL_USERNAME', '')
    MAIL_PASSWORD           = os.getenv('MAIL_PASSWORD', '')
    MAIL_DEFAULT_SENDER     = os.getenv('MAIL_DEFAULT_SENDER', 'noreply@courtbook.in')

    # ── Payment gateway (Razorpay) ────────────────────────────────────────────
    RAZORPAY_KEY_ID         = clean_env('RAZORPAY_KEY_ID')
    RAZORPAY_KEY_SECRET     = clean_env('RAZORPAY_KEY_SECRET')
    RAZORPAY_CURRENCY       = clean_env('RAZORPAY_CURRENCY', 'INR').upper()
    # ── AI / Chatbot ──────────────────────────────────────────────────────────
    GROQ_API_KEY            = os.getenv('GROQ_API_KEY', os.getenv('ANTHROPIC_API_KEY', ''))
    GROQ_API_URL            = os.getenv('GROQ_API_URL', 'https://api.groq.com/openai/v1/chat/completions')
    CHATBOT_MODEL           = os.getenv('CHATBOT_MODEL', 'llama-3.3-70b-versatile')
    CHATBOT_MAX_TOKENS      = int(os.getenv('CHATBOT_MAX_TOKENS', 1024))
    CHATBOT_SYSTEM_PROMPT   = os.getenv(
        'CHATBOT_SYSTEM_PROMPT',
        'You are CourtBot, a helpful AI assistant for CourtBook, an indoor sports court booking platform. '
        'Help users with bookings, pricing, cancellations, venue info, and general queries. '
        'Be friendly, concise, and always guide users toward making or managing a booking.'
    )

    # ── Booking settings ──────────────────────────────────────────────────────
    BOOKING_SLOT_DURATION_MINUTES   = int(os.getenv('BOOKING_SLOT_DURATION_MINUTES', 60))
    BOOKING_ADVANCE_DAYS            = int(os.getenv('BOOKING_ADVANCE_DAYS', 30))
    BOOKING_CANCELLATION_HOURS      = int(os.getenv('BOOKING_CANCELLATION_HOURS', 2))
    PLATFORM_FEE_INR                = int(os.getenv('PLATFORM_FEE_INR', 10))
    LOYALTY_POINTS_PER_100_INR      = int(os.getenv('LOYALTY_POINTS_PER_100_INR', 10))
    LOYALTY_REDEMPTION_THRESHOLD    = int(os.getenv('LOYALTY_REDEMPTION_THRESHOLD', 200))

    # ── Rate limiting ─────────────────────────────────────────────────────────
    RATELIMIT_DEFAULT           = os.getenv('RATELIMIT_DEFAULT', '200 per day;50 per hour')
    RATELIMIT_LOGIN             = os.getenv('RATELIMIT_LOGIN', '10 per minute')
    RATELIMIT_CHATBOT           = os.getenv('RATELIMIT_CHATBOT', '30 per minute')

    # ── Logging ───────────────────────────────────────────────────────────────
    LOG_LEVEL   = os.getenv('LOG_LEVEL', 'INFO')
    LOG_FILE    = os.path.join(BASE_DIR, 'logs', 'courtbook.log')

    # ── Static / template paths ───────────────────────────────────────────────
    STATIC_FOLDER   = 'static'
    TEMPLATE_FOLDER = 'templates'


class DevelopmentConfig(Config):
    DEBUG                           = True
    LOG_LEVEL                       = 'DEBUG'
    # Disable flask-debugtoolbar — it is NOT compatible with Flask 3.x
    # (it imports flask.debughelpers which was removed in Flask 3.0)
    DEBUG_TB_ENABLED                = False
    DEBUG_TB_INTERCEPT_REDIRECTS    = False


class TestingConfig(Config):
    TESTING                 = True
    DEBUG                   = True
    DATABASE_PATH           = ':memory:'    # Use in-memory SQLite for tests
    WTF_CSRF_ENABLED        = False
    MAIL_SUPPRESS_SEND      = True


class ProductionConfig(Config):
    DEBUG                           = False
    SESSION_COOKIE_SECURE           = True   # HTTPS only
    SESSION_COOKIE_HTTPONLY         = True
    SESSION_COOKIE_SAMESITE         = 'Strict'


# ── Config map ────────────────────────────────────────────────────────────────
config_map = {
    'development': DevelopmentConfig,
    'testing':     TestingConfig,
    'production':  ProductionConfig,
    'default':     DevelopmentConfig,
}

def get_config(env: str = None) -> Config:
    """Return the config class for the given environment string."""
    env = env or os.getenv('FLASK_ENV', 'development')
    return config_map.get(env, DevelopmentConfig)
