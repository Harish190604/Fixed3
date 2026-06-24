# Indoor Court Booking AI

Indoor Court Booking AI is a Flask-based web application for booking indoor sports courts. It supports user registration and login, sport and venue selection, court availability checks, booking history, offers/coupons, Razorpay payment flow, refunds, profile management, and chatbot-ready project structure.

## Features

- User registration, login, logout, profile update, and password reset
- Email verification and reset-password token support
- Sport selection and multi-step court booking flow
- Venue and court browsing APIs
- Time-slot availability checking
- Booking confirmation and booking history
- Coupon validation and offer management
- Razorpay checkout, payment verification, webhook handling, and refunds
- Loyalty points after successful payment
- SQLite database with initialization script
- Utility modules for validation, session handling, email, tokens, and booking slots

## Tech Stack

- Python 3
- Flask
- SQLite
- Flask-Bcrypt
- itsdangerous
- Razorpay
- python-dotenv
- HTML, CSS, JavaScript

## Project Structure

```text
IndoorCourtBookingAI/
|-- app.py
|-- config.py
|-- requirements.txt
|-- .env
|-- README.md
|-- database/
|   |-- indoor_court.db
|   |-- db.py
|   `-- init_db.py
|-- templates/
|   |-- index.html
|   |-- login.html
|   |-- register.html
|   |-- dashboard.html
|   |-- select_sport.html
|   |-- booking_details.html
|   |-- location.html
|   |-- courts.html
|   |-- payment.html
|   |-- confirmation.html
|   |-- booking_history.html
|   |-- profile.html
|   `-- chatbot.html
|-- static/
|   |-- css/
|   |-- js/
|   `-- images/
|-- routes/
|   |-- auth_routes.py
|   |-- booking_routes.py
|   |-- court_routes.py
|   |-- payment_routes.py
|   |-- offer_routes.py
|   `-- chatbot_routes.py
|-- models/
|   |-- user.py
|   |-- court.py
|   |-- booking.py
|   |-- payment.py
|   `-- offer.py
|-- utils/
|   |-- helper.py
|   |-- validators.py
|   `-- session_manager.py
`-- docs/
    |-- Flowchart.png
    |-- ER_Diagram.png
    `-- Report.pdf
```

## Installation

1. Clone or open the project folder.

```powershell
cd "e:\Harish\Projects & Course\Ascentz\Indoor_Court_Booking"
```

2. Create and activate a virtual environment.

```powershell
python -m venv .venv
.venv\Scripts\activate
```

3. Install dependencies.

```powershell
pip install -r requirements.txt
```

## Environment Variables

Create or update the `.env` file in the project root.

```env
SECRET_KEY=change-this-secret-key
FLASK_ENV=development
FLASK_DEBUG=True
FLASK_HOST=0.0.0.0
FLASK_PORT=5000

DATABASE_PATH=database/indoor_court.db

MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=True
MAIL_USE_SSL=False
MAIL_USERNAME=
MAIL_PASSWORD=
MAIL_DEFAULT_SENDER=noreply@courtbook.in

RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
RAZORPAY_CURRENCY=INR
RAZORPAY_WEBHOOK_SECRET=

ANTHROPIC_API_KEY=
CHATBOT_MODEL=claude-sonnet-4-20250514
CHATBOT_MAX_TOKENS=1024
```

Email and Razorpay values can be left empty while developing basic booking screens, but payment and email sending need valid credentials.

## Database Setup

Initialize the SQLite database:

```powershell
python database\init_db.py
```

The app also attempts to initialize the database when running `app.py`.

## Run The Application

```powershell
python app.py
```

Open the app in your browser:

```text
http://localhost:5000
```

## Main Routes

### Public Pages

- `GET /` - Home page
- `GET /auth/login` - Login page
- `GET /auth/register` - Registration page

### Auth Routes

- `POST /auth/register` - Create account
- `POST /auth/login` - Login
- `GET /auth/logout` - Logout
- `POST /auth/forgot-password` - Send password reset email
- `GET, POST /auth/reset-password/<token>` - Reset password
- `GET /auth/verify-email/<token>` - Verify email
- `POST /auth/api/check-email` - Check email availability
- `POST /auth/profile/update` - Update profile
- `POST /auth/profile/change-password` - Change password
- `POST /auth/profile/sport-preferences` - Save preferred sports

### Booking Routes

- `GET /booking/select-sport` - Select sport
- `GET, POST /booking/details` - Choose date, time, duration, and players
- `GET /booking/api/slots` - Get available time slots
- `GET, POST /booking/location` - Select venue/location
- `GET /booking/api/venues` - Search venues
- `GET, POST /booking/courts` - Select court
- `GET, POST /booking/confirm` - Confirm booking before payment
- `GET /booking/history` - Booking history
- `GET /booking/api/my-bookings` - Booking history as JSON
- `POST /booking/cancel/<booking_id>` - Cancel booking
- `GET /booking/confirmation/<booking_ref>` - Booking confirmation page

### Court Routes

- `GET /court/sports` - List sports
- `GET /court/sports/<sport_id>` - Sport details
- `GET /court/venues` - List venues
- `GET /court/venues/<venue_id>` - Venue details
- `GET /court/venues/<venue_id>/courts` - Courts in a venue
- `GET /court/courts/<court_id>` - Court details
- `GET /court/courts/<court_id>/availability` - Court availability
- `GET /court/available` - Available courts by filters

### Payment Routes

- `GET, POST /payment/checkout` - Checkout and Razorpay order creation
- `POST /payment/verify` - Verify Razorpay payment
- `POST /payment/failed` - Mark failed payment
- `POST /payment/webhook` - Razorpay webhook endpoint
- `POST /payment/apply-coupon` - Apply coupon
- `GET /payment/history` - Payment history
- `POST /payment/refund/<booking_id>` - Initiate refund

### Offer Routes

- `GET /offer/` - List active offers
- `POST /offer/validate` - Validate coupon
- `GET /offer/<offer_id>` - Offer details

## Utilities

The `utils` folder contains shared helper code:

- `helper.py` - login decorator, token generation, email sending, time-slot generation, file validation, formatting helpers
- `validators.py` - email, phone, password, date, time, and number validation
- `session_manager.py` - session helpers for login state and booking progress

## Common Commands

Install dependencies:

```powershell
pip install -r requirements.txt
```

Run the app:

```powershell
python app.py
```

Initialize database:

```powershell
python database\init_db.py
```

Check Python syntax:

```powershell
python -m compileall .
```

## Notes

- Use a strong `SECRET_KEY` in production.
- Configure Razorpay keys before testing real payment flow.
- Configure SMTP credentials before testing email verification and password reset.
- Do not commit real `.env` secrets to a public repository.
- For production, set `FLASK_ENV=production` and serve the app with a production WSGI server.
