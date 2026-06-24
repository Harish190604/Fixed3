from flask import Flask, render_template, redirect, url_for, session, request, flash
from config import Config
from database.db import init_app
from routes.auth_routes import auth_bp
from routes.booking_routes import booking_bp
from routes.court_routes import court_bp
from routes.payment_routes import payment_bp
from routes.offer_routes import offer_bp
from routes.chatbot_routes import chatbot_bp
from utils.offers import get_today_offer
import os

# flask-debugtoolbar is NOT compatible with Flask 3.x (removed flask.debughelpers).
# Guard against it being installed in the venv from an older requirements.txt.
try:
    from flask_debugtoolbar import DebugToolbarExtension as _DTB  # noqa: F401
    _dtb_available = True
except Exception:
    _dtb_available = False

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # ── Initialize database ──────────────────────────────────────────────────
    init_app(app)

    # ── Register blueprints ──────────────────────────────────────────────────
    app.register_blueprint(auth_bp,     url_prefix='/auth')
    app.register_blueprint(booking_bp,  url_prefix='/booking')
    app.register_blueprint(court_bp,    url_prefix='/court')
    app.register_blueprint(payment_bp,  url_prefix='/payment')
    app.register_blueprint(offer_bp,    url_prefix='/offer')
    app.register_blueprint(chatbot_bp,  url_prefix='/chatbot')

    # ── Root routes ──────────────────────────────────────────────────────────
    @app.route('/')
    def index():
        return render_template('index.html', today_offer=get_today_offer())

    @app.route('/favicon.ico')
    def favicon():
        return '', 204

    @app.route('/profile')
    def profile():
        if 'user_id' not in session:
            # Not logged in — redirect with message
            flash('Please log in to view your profile.', 'warning')
            return redirect(url_for('auth.login', next=request.full_path.rstrip("?")))
        # Pass user data to template
        from models.user import User
        user = User.find_by_id(session['user_id'])
        if not user:
            session.clear()
            flash('Please log in again.', 'warning')
            return redirect(url_for('auth.login', next=url_for('profile')))
        return render_template('profile.html', user=user)

    # ── Error handlers ───────────────────────────────────────────────────────
    @app.errorhandler(404)
    def not_found(e):
        return render_template('index.html', today_offer=get_today_offer()), 404

    @app.errorhandler(500)
    def server_error(e):
        return {'error': 'Internal server error'}, 500

    return app


app = create_app()

if __name__ == '__main__':
    # Auto-create DB tables only on the first run.
    if not os.path.exists(app.config['DATABASE_PATH']):
        from database.init_db import initialize_database
        with app.app_context():
            initialize_database()

    app.run(
        host=os.getenv('FLASK_HOST', '0.0.0.0'),
        port=int(os.getenv('FLASK_PORT', 5000)),
        debug=os.getenv('FLASK_DEBUG', 'True') == 'True'
    )
