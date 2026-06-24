"""
init_db.py
──────────
Creates all tables and seeds initial data (sports, venues, courts, offers).
Run automatically on first startup via app.py, or manually:

    python -c "from database.init_db import initialize_database; initialize_database()"
"""

import sqlite3
import os
from datetime import datetime, date, timedelta
from flask import current_app


# ── SQL: table creation ───────────────────────────────────────────────────────

SCHEMA_SQL = """
-- ─────────────────────────────────────────────────────────────────
-- USERS
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name      TEXT    NOT NULL,
    last_name       TEXT    NOT NULL,
    email           TEXT    NOT NULL UNIQUE,
    phone           TEXT,
    password_hash   TEXT    NOT NULL,
    dob             TEXT,
    gender          TEXT    CHECK(gender IN ('Male','Female','Other','Prefer not to say')),
    city            TEXT    DEFAULT 'Chennai',
    profile_pic     TEXT    DEFAULT 'default.png',
    is_active       INTEGER DEFAULT 1,
    is_verified     INTEGER DEFAULT 0,
    loyalty_points  INTEGER DEFAULT 0,
    created_at      TEXT    DEFAULT (datetime('now')),
    updated_at      TEXT    DEFAULT (datetime('now'))
);

-- ─────────────────────────────────────────────────────────────────
-- SPORTS
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS sports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    icon        TEXT    NOT NULL,
    description TEXT,
    base_price  REAL    NOT NULL DEFAULT 150.0,
    is_active   INTEGER DEFAULT 1
);

-- ─────────────────────────────────────────────────────────────────
-- VENUES
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS venues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    address     TEXT    NOT NULL,
    area        TEXT    NOT NULL,
    city        TEXT    NOT NULL DEFAULT 'Chennai',
    pincode     TEXT,
    latitude    REAL,
    longitude   REAL,
    phone       TEXT,
    email       TEXT,
    open_time   TEXT    DEFAULT '06:00',
    close_time  TEXT    DEFAULT '22:00',
    rating      REAL    DEFAULT 4.5,
    amenities   TEXT,               -- JSON array stored as text
    image       TEXT    DEFAULT 'venue_default.jpg',
    is_active   INTEGER DEFAULT 1,
    created_at  TEXT    DEFAULT (datetime('now'))
);

-- ─────────────────────────────────────────────────────────────────
-- COURTS
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS courts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_id        INTEGER NOT NULL REFERENCES venues(id) ON DELETE CASCADE,
    sport_id        INTEGER NOT NULL REFERENCES sports(id) ON DELETE CASCADE,
    name            TEXT    NOT NULL,
    court_type      TEXT,
    price_per_hour  REAL    NOT NULL,
    amenities       TEXT,           -- JSON array stored as text
    is_active       INTEGER DEFAULT 1,
    created_at      TEXT    DEFAULT (datetime('now')),
    UNIQUE(venue_id, sport_id, name)
);

-- ─────────────────────────────────────────────────────────────────
-- BOOKINGS
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bookings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_ref     TEXT    NOT NULL UNIQUE,    -- e.g. CBK-2025-00847
    user_id         INTEGER NOT NULL REFERENCES users(id),
    court_id        INTEGER NOT NULL REFERENCES courts(id),
    sport_id        INTEGER NOT NULL REFERENCES sports(id),
    venue_id        INTEGER NOT NULL REFERENCES venues(id),
    booking_date    TEXT    NOT NULL,           -- YYYY-MM-DD
    start_time      TEXT    NOT NULL,           -- HH:MM
    end_time        TEXT    NOT NULL,           -- HH:MM
    duration_hours  REAL    NOT NULL DEFAULT 1.0,
    num_players     INTEGER DEFAULT 2,
    status          TEXT    NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending','confirmed','completed','cancelled')),
    notes           TEXT,
    created_at      TEXT    DEFAULT (datetime('now')),
    updated_at      TEXT    DEFAULT (datetime('now'))
);

-- ─────────────────────────────────────────────────────────────────
-- PAYMENTS
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS payments (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id          INTEGER NOT NULL REFERENCES bookings(id),
    user_id             INTEGER NOT NULL REFERENCES users(id),
    razorpay_order_id   TEXT,
    razorpay_payment_id TEXT,
    razorpay_signature  TEXT,
    amount              REAL    NOT NULL,       -- total in INR
    subtotal            REAL    NOT NULL,
    platform_fee        REAL    NOT NULL DEFAULT 10.0,
    discount            REAL    NOT NULL DEFAULT 0.0,
    coupon_code         TEXT,
    payment_method      TEXT,                  -- card / upi / wallet / netbanking
    status              TEXT    NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending','paid','failed','refunded')),
    paid_at             TEXT,
    refunded_at         TEXT,
    created_at          TEXT    DEFAULT (datetime('now'))
);

-- ─────────────────────────────────────────────────────────────────
-- OFFERS / COUPONS
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS offers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT    NOT NULL UNIQUE,
    title           TEXT    NOT NULL,
    description     TEXT,
    discount_type   TEXT    NOT NULL DEFAULT 'flat'
                    CHECK(discount_type IN ('flat','percent')),
    discount_value  REAL    NOT NULL,           -- INR for flat, 0-100 for percent
    min_order_amt   REAL    DEFAULT 0.0,
    max_discount    REAL,                       -- cap for percent discounts
    usage_limit     INTEGER DEFAULT 1,          -- per user
    total_uses      INTEGER DEFAULT 0,
    valid_from      TEXT    NOT NULL,
    valid_until     TEXT    NOT NULL,
    is_active       INTEGER DEFAULT 1,
    created_at      TEXT    DEFAULT (datetime('now'))
);

-- ─────────────────────────────────────────────────────────────────
-- OFFER USAGE (tracks which user used which coupon)
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS offer_usage (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    offer_id    INTEGER NOT NULL REFERENCES offers(id),
    user_id     INTEGER NOT NULL REFERENCES users(id),
    booking_id  INTEGER REFERENCES bookings(id),
    used_at     TEXT    DEFAULT (datetime('now')),
    UNIQUE(offer_id, user_id)
);

-- ─────────────────────────────────────────────────────────────────
-- CHAT HISTORY
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS chat_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER REFERENCES users(id),
    session_id  TEXT    NOT NULL,
    role        TEXT    NOT NULL CHECK(role IN ('user','assistant')),
    content     TEXT    NOT NULL,
    created_at  TEXT    DEFAULT (datetime('now'))
);

-- ─────────────────────────────────────────────────────────────────
-- SPORT PREFERENCES (user's favourite sports)
-- ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS user_sport_preferences (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    sport_id    INTEGER NOT NULL REFERENCES sports(id) ON DELETE CASCADE,
    UNIQUE(user_id, sport_id)
);

-- ─────────────────────────────────────────────────────────────────
-- INDEXES for fast lookups
-- ─────────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_bookings_user       ON bookings(user_id);
CREATE INDEX IF NOT EXISTS idx_bookings_court_date ON bookings(court_id, booking_date);
CREATE INDEX IF NOT EXISTS idx_bookings_status     ON bookings(status);
CREATE INDEX IF NOT EXISTS idx_payments_booking    ON payments(booking_id);
CREATE INDEX IF NOT EXISTS idx_chat_user_session   ON chat_messages(user_id, session_id);
CREATE INDEX IF NOT EXISTS idx_courts_venue_sport  ON courts(venue_id, sport_id);
"""


# ── Seed data ─────────────────────────────────────────────────────────────────

SEED_SPORTS = [
    ('Badminton',    '🏸', 'Singles & doubles on synthetic mat or wooden floor courts.', 150.0),
    ('Billiards',    '🎱', 'Pool & snooker tables with cue rentals available.',           200.0),
    ('Table Tennis', '🏓', 'Indoor TT tables for singles and doubles play.',              120.0),
    ('Basketball',   '🏀', 'Half-court and full-court indoor basketball.',                400.0),
    ('Bowling',      '🎳', 'Regular and cosmic bowling lanes.',                           250.0),
    ('Squash',       '🎾', 'Singles and doubles squash courts.',                          180.0),
    ('Volleyball',   '🏐', 'Indoor volleyball courts for recreational play.',             350.0),
]

SEED_VENUES = [
    # ── Chennai venues ───────────────────────────────────────────────────────
    ('SportZone Anna Nagar', '4th Ave, Anna Nagar',       'Anna Nagar', 'Chennai', '600040', 13.0850, 80.2101,
     '044-23456789', 'sportzone@courtbook.in',  '06:00', '22:00', 4.8,
     '["AC","Parking","Changing rooms","Cafeteria","Pro shop"]', 'venue_sportzone.jpg'),

    ('BreakZone T. Nagar',   'Pondy Bazaar, T. Nagar',    'T. Nagar',   'Chennai', '600017', 13.0418, 80.2341,
     '044-23456790', 'breakzone@courtbook.in',  '08:00', '22:00', 4.6,
     '["Premium tables","Café inside","AC","Locker room"]', 'venue_breakzone.jpg'),

    ('PlayArena Velachery',  'Velachery Main Rd',          'Velachery',  'Chennai', '600042', 12.9790, 80.2178,
     '044-23456791', 'playarena@courtbook.in',  '06:00', '23:00', 4.5,
     '["Multi-sport","Kids zone","Snacks","AC","Parking"]', 'venue_playarena.jpg'),

    ('CourtKing Ambattur',   'Ambattur Industrial Estate', 'Ambattur',   'Chennai', '600058', 13.1143, 80.1548,
     '044-23456792', 'courtking@courtbook.in',  '06:00', '22:00', 4.9,
     '["New facility","Professional grade","AC","Parking","Showers"]', 'venue_courtking.jpg'),

    ('ActiveHub Adyar',      'LB Road, Adyar',             'Adyar',      'Chennai', '600020', 13.0067, 80.2573,
     '044-23456793', 'activehub@courtbook.in',  '06:00', '21:00', 4.3,
     '["Near beach","Yoga studio","AC","Cafeteria"]', 'venue_activehub.jpg'),

    # ── Coimbatore venues ─────────────────────────────────────────────────────
    ('SmashPoint RS Puram',  '100 Feet Rd, RS Puram',      'RS Puram',   'Coimbatore', '641002', 11.0110, 76.9630,
     '0422-2345001', 'smashpoint@courtbook.in', '06:00', '22:00', 4.7,
     '["AC","Parking","Changing rooms","Cafeteria"]', 'venue_smashpoint.jpg'),

    ('CourtYard Saibaba Colony', 'Mettupalayam Rd, Saibaba Colony', 'Saibaba Colony', 'Coimbatore', '641011', 11.0230, 76.9540,
     '0422-2345002', 'courtyard_cbe@courtbook.in', '06:00', '22:00', 4.6,
     '["AC","Parking","Pro shop","Water station"]', 'venue_courtyardcbe.jpg'),

    ('ArenaX Peelamedu',     'Avinashi Rd, Peelamedu',     'Peelamedu',  'Coimbatore', '641004', 11.0270, 77.0180,
     '0422-2345003', 'arenax@courtbook.in',     '05:30', '23:00', 4.8,
     '["AC","Parking","Changing rooms","Cafeteria","Video analysis"]', 'venue_arenax.jpg'),

    ('PlayZone Gandhipuram',  'Cross Cut Rd, Gandhipuram',  'Gandhipuram','Coimbatore', '641012', 11.0190, 76.9720,
     '0422-2345004', 'playzone@courtbook.in',   '06:00', '22:00', 4.4,
     '["AC","Snacks","Parking"]', 'venue_playzone.jpg'),

    ('SportNest Singanallur', 'Trichy Rd, Singanallur',     'Singanallur','Coimbatore', '641005', 10.9990, 77.0350,
     '0422-2345005', 'sportnest@courtbook.in',  '06:00', '21:00', 4.5,
     '["AC","Parking","Showers","Kids area"]', 'venue_sportnest.jpg'),

    # ── Bangalore venues ──────────────────────────────────────────────────────
    ('SmashArena Indiranagar',  '100 Feet Rd, Indiranagar',       'Indiranagar',   'Bangalore', '560038', 12.9784, 77.6408,
     '080-41234001', 'smashindira@courtbook.in', '06:00', '22:00', 4.8,
     '["AC","Parking","Changing rooms","Cafeteria","Pro shop"]', 'venue_smashindira.jpg'),

    ('CourtElite Koramangala',  '80 Feet Rd, Koramangala',        'Koramangala',   'Bangalore', '560034', 12.9352, 77.6245,
     '080-41234002', 'courtelite@courtbook.in',  '06:00', '23:00', 4.7,
     '["AC","Parking","Multi-sport","Video analysis","Showers"]', 'venue_courtelite.jpg'),

    ('PlayHub Whitefield',      'ITPL Main Rd, Whitefield',       'Whitefield',    'Bangalore', '560066', 12.9698, 77.7499,
     '080-41234003', 'playhub@courtbook.in',     '05:30', '22:00', 4.5,
     '["AC","Parking","Snacks","Water station"]', 'venue_playhub.jpg'),

    ('SportZone Jayanagar',     '4th Block, Jayanagar',           'Jayanagar',     'Bangalore', '560041', 12.9306, 77.5832,
     '080-41234004', 'sportzone_blr@courtbook.in','06:00','22:00', 4.6,
     '["AC","Parking","Pro shop","Locker room"]', 'venue_sportzoneblr.jpg'),

    ('ArenaMax HSR Layout',     '27th Main, HSR Layout',          'HSR Layout',    'Bangalore', '560102', 12.9116, 77.6474,
     '080-41234005', 'arenamax@courtbook.in',    '06:00', '21:00', 4.4,
     '["AC","Parking","Cafeteria","Kids zone"]', 'venue_arenamax.jpg'),

    # ── Trichy venues ─────────────────────────────────────────────────────────
    ('CourtFirst Thillai Nagar','Thillai Nagar Main Rd',          'Thillai Nagar', 'Trichy',    '620018', 10.8231, 78.6872,
     '0431-2345001', 'courtfirst@courtbook.in',  '06:00', '22:00', 4.6,
     '["AC","Parking","Cafeteria","Changing rooms"]', 'venue_courtfirst.jpg'),

    ('SmashZone Srirangam',     'Srirangam Main Rd',              'Srirangam',     'Trichy',    '620006', 10.8600, 78.6900,
     '0431-2345002', 'smashzone@courtbook.in',   '06:00', '22:00', 4.5,
     '["AC","Parking","Water station"]', 'venue_smashzone.jpg'),

    ('PlayPark KK Nagar Trichy','KK Nagar West Blvd',             'KK Nagar',      'Trichy',    '620021', 10.8050, 78.6800,
     '0431-2345003', 'playpark@courtbook.in',    '06:00', '21:00', 4.4,
     '["Fan-cooled","Parking","Snacks"]', 'venue_playpark.jpg'),

    ('SportNest Ariyamangalam', 'Ariyamangalam Main Rd',          'Ariyamangalam', 'Trichy',    '620010', 10.7934, 78.7462,
     '0431-2345004', 'sportnest_tcy@courtbook.in','06:00','22:00', 4.7,
     '["AC","Parking","Pro shop","Showers"]', 'venue_sportnest_tcy.jpg'),

    ('ActiveCourt Woraiyur',    'Woraiyur High Rd',               'Woraiyur',      'Trichy',    '620003', 10.8345, 78.7080,
     '0431-2345005', 'activecourt@courtbook.in', '05:30', '22:00', 4.5,
     '["AC","Parking","Changing rooms","Cafeteria"]', 'venue_activecourt.jpg'),

    # ── Madurai venues ────────────────────────────────────────────────────────
    ('CourtYard Anna Nagar Mdu','Anna Nagar, Madurai',            'Anna Nagar',    'Madurai',   '625020', 9.9312,  78.1195,
     '0452-2345001', 'courtyard_mdu@courtbook.in','06:00','22:00', 4.6,
     '["AC","Parking","Cafeteria","Changing rooms"]', 'venue_courtyard_mdu.jpg'),

    ('SmashPoint KK Nagar Mdu', 'KK Nagar, Madurai',             'KK Nagar',      'Madurai',   '625017', 9.9189,  78.1012,
     '0452-2345002', 'smashpoint_mdu@courtbook.in','06:00','22:00',4.7,
     '["AC","Parking","Pro shop","Water station"]', 'venue_smashpoint_mdu.jpg'),

    ('PlayArena Bypass Rd Mdu', 'Madurai Bypass Rd',              'Bypass Road',   'Madurai',   '625016', 9.9603,  78.1215,
     '0452-2345003', 'playarena_mdu@courtbook.in','05:30','23:00', 4.5,
     '["AC","Parking","Multi-sport","Snacks"]', 'venue_playarena_mdu.jpg'),

    ('ArenaElite Thirunagar',   'Thirunagar Main Rd',             'Thirunagar',    'Madurai',   '625006', 9.9041,  78.1192,
     '0452-2345004', 'arenaelite@courtbook.in',  '06:00', '22:00', 4.4,
     '["Fan-cooled","Parking","Standard courts"]', 'venue_arenaelite.jpg'),

    ('SportHub Vilangudi',      'Vilangudi Main Rd',              'Vilangudi',     'Madurai',   '625009', 9.9756,  78.1483,
     '0452-2345005', 'sporthub@courtbook.in',    '06:00', '21:00', 4.6,
     '["AC","Parking","Cafeteria","Showers","Kids zone"]', 'venue_sporthub.jpg'),
]

# (venue_index, sport_name, court_name, court_type, price_per_hour, amenities)
SEED_COURTS = [
    # SportZone — Badminton
    (1, 'Badminton', 'Court 1', 'Synthetic mat · Singles & doubles',   150.0, '["AC","New net","Good lighting"]'),
    (1, 'Badminton', 'Court 2', 'Wooden floor · Singles & doubles',    150.0, '["AC","Pro net"]'),
    (1, 'Badminton', 'Court 3', 'Synthetic mat · Doubles preferred',   150.0, '["AC","New net"]'),
    (1, 'Badminton', 'Court 4 — Premium', 'Hardwood · Tournament grade', 220.0, '["AC","Pro lighting","Video replay"]'),
    (1, 'Badminton', 'Court 5', 'Synthetic mat · Singles & doubles',   130.0, '["Fan-cooled","Standard net"]'),
    # BreakZone — Billiards
    (2, 'Billiards', 'Table 1', 'Pool · 8-ball & 9-ball',              200.0, '["AC","Premium cues","Good lighting"]'),
    (2, 'Billiards', 'Table 2', 'Snooker · Full size',                 220.0, '["AC","Professional table"]'),
    (2, 'Billiards', 'Table 3', 'Pool · 8-ball',                       180.0, '["AC","Standard cues"]'),
    # PlayArena — Table Tennis
    (3, 'Table Tennis', 'TT Table 1', 'Butterfly table · Singles',     120.0, '["AC","Pro paddles available"]'),
    (3, 'Table Tennis', 'TT Table 2', 'Stiga table · Doubles',         120.0, '["AC"]'),
    # CourtKing — Basketball
    (4, 'Basketball', 'Court A', 'Full court · Hardwood',              400.0, '["AC","Shot clocks","Scoreboard"]'),
    (4, 'Basketball', 'Court B', 'Half court · Hardwood',              250.0, '["AC","Hoops","Good lighting"]'),
    # ActiveHub — Squash
    (5, 'Squash', 'Squash Court 1', 'Glass back wall · Singles',       180.0, '["AC","Viewing gallery"]'),
    (5, 'Squash', 'Squash Court 2', 'Standard · Singles & doubles',    180.0, '["AC"]'),

    # SmashPoint RS Puram (Coimbatore) — Badminton & Table Tennis
    (6, 'Badminton',     'Court 1', 'Synthetic mat · Singles & doubles', 140.0, '["AC","New net","Good lighting"]'),
    (6, 'Badminton',     'Court 2', 'Wooden floor · Doubles preferred',  140.0, '["AC","Pro net"]'),
    (6, 'Badminton',     'Court 3 — Premium', 'Hardwood · Tournament',   200.0, '["AC","Pro lighting"]'),
    (6, 'Table Tennis',  'TT Table 1', 'Butterfly table · Singles',      110.0, '["AC","Pro paddles"]'),

    # CourtYard Saibaba Colony (Coimbatore) — Badminton & Billiards
    (7, 'Badminton',     'Court A', 'Synthetic mat · Singles & doubles', 130.0, '["AC","Standard net"]'),
    (7, 'Badminton',     'Court B', 'Synthetic mat · Singles & doubles', 130.0, '["AC","New net"]'),
    (7, 'Billiards',     'Table 1', 'Pool · 8-ball & 9-ball',            190.0, '["AC","Premium cues"]'),
    (7, 'Billiards',     'Table 2', 'Snooker · Full size',               210.0, '["AC","Professional table"]'),

    # ArenaX Peelamedu (Coimbatore) — Basketball, Badminton, Squash
    (8, 'Basketball',    'Court A', 'Full court · Hardwood',             380.0, '["AC","Shot clocks","Scoreboard"]'),
    (8, 'Basketball',    'Court B', 'Half court · Hardwood',             240.0, '["AC","Hoops"]'),
    (8, 'Badminton',     'Court 1', 'Synthetic mat · Singles & doubles', 140.0, '["AC","Pro net"]'),
    (8, 'Squash',        'Squash Court 1', 'Glass back · Singles',       170.0, '["AC","Viewing area"]'),

    # PlayZone Gandhipuram (Coimbatore) — Badminton & Table Tennis
    (9, 'Badminton',     'Court 1', 'Synthetic mat · Singles',           120.0, '["Fan-cooled","Standard net"]'),
    (9, 'Badminton',     'Court 2', 'Synthetic mat · Doubles',           120.0, '["Fan-cooled"]'),
    (9, 'Table Tennis',  'TT Table 1', 'Stiga table',                   100.0, '["Fan-cooled"]'),
    (9, 'Table Tennis',  'TT Table 2', 'Standard table',                100.0, '["Fan-cooled"]'),

    # SportNest Singanallur (Coimbatore) — Billiards & Squash
    (10, 'Billiards',    'Table 1', 'Pool · 8-ball',                    180.0, '["AC","Standard cues"]'),
    (10, 'Billiards',    'Table 2', 'Pool · 9-ball',                    180.0, '["AC","Premium cues"]'),
    (10, 'Squash',       'Squash Court 1', 'Standard · Singles',        160.0, '["AC"]'),
    (10, 'Squash',       'Squash Court 2', 'Standard · Doubles',        160.0, '["AC","Good lighting"]'),

    # SmashArena Indiranagar (Bangalore) — Badminton & Squash
    (11, 'Badminton',    'Court 1', 'Synthetic mat · Singles & doubles', 160.0, '["AC","New net","Good lighting"]'),
    (11, 'Badminton',    'Court 2', 'Wooden floor · Doubles preferred',  160.0, '["AC","Pro net"]'),
    (11, 'Badminton',    'Court 3 — Premium', 'Hardwood · Tournament',   240.0, '["AC","Pro lighting","Video replay"]'),
    (11, 'Squash',       'Squash Court 1', 'Glass back wall · Singles',  190.0, '["AC","Viewing gallery"]'),
    (11, 'Squash',       'Squash Court 2', 'Standard · Doubles',         190.0, '["AC"]'),

    # CourtElite Koramangala (Bangalore) — Badminton & Basketball
    (12, 'Badminton',    'Court A', 'Synthetic mat · Singles & doubles', 150.0, '["AC","Standard net"]'),
    (12, 'Badminton',    'Court B', 'Synthetic mat · Doubles',           150.0, '["AC","New net"]'),
    (12, 'Badminton',    'Court C — Premium', 'Hardwood · Tournament',   220.0, '["AC","Pro lighting"]'),
    (12, 'Basketball',   'Court A', 'Full court · Hardwood',             420.0, '["AC","Shot clocks","Scoreboard"]'),
    (12, 'Basketball',   'Court B', 'Half court · Hardwood',             260.0, '["AC","Hoops"]'),

    # PlayHub Whitefield (Bangalore) — Table Tennis & Badminton
    (13, 'Table Tennis', 'TT Table 1', 'Butterfly table · Singles',     130.0, '["AC","Pro paddles"]'),
    (13, 'Table Tennis', 'TT Table 2', 'Stiga table · Doubles',          130.0, '["AC"]'),
    (13, 'Table Tennis', 'TT Table 3', 'Standard table',                 110.0, '["AC"]'),
    (13, 'Badminton',    'Court 1', 'Synthetic mat · Singles',           140.0, '["AC","Standard net"]'),
    (13, 'Badminton',    'Court 2', 'Synthetic mat · Doubles',           140.0, '["AC","New net"]'),

    # SportZone Jayanagar (Bangalore) — Badminton & Billiards
    (14, 'Badminton',    'Court 1', 'Wooden floor · Singles & doubles',  155.0, '["AC","Pro net","Good lighting"]'),
    (14, 'Badminton',    'Court 2', 'Synthetic mat · Singles & doubles', 145.0, '["AC","New net"]'),
    (14, 'Billiards',    'Table 1', 'Pool · 8-ball & 9-ball',            210.0, '["AC","Premium cues","Good lighting"]'),
    (14, 'Billiards',    'Table 2', 'Snooker · Full size',               230.0, '["AC","Professional table"]'),
    (14, 'Billiards',    'Table 3', 'Pool · 8-ball',                     190.0, '["AC","Standard cues"]'),

    # ArenaMax HSR Layout (Bangalore) — Squash & Badminton
    (15, 'Squash',       'Squash Court 1', 'Glass back · Singles',       185.0, '["AC","Viewing area"]'),
    (15, 'Squash',       'Squash Court 2', 'Standard · Doubles',         185.0, '["AC"]'),
    (15, 'Badminton',    'Court 1', 'Synthetic mat · Singles',           140.0, '["AC","Standard net"]'),
    (15, 'Badminton',    'Court 2', 'Synthetic mat · Doubles',           140.0, '["AC"]'),
    (15, 'Table Tennis', 'TT Table 1', 'Standard table',                 110.0, '["Fan-cooled"]'),

    # CourtFirst Thillai Nagar (Trichy) — Badminton & Squash
    (16, 'Badminton',    'Court 1', 'Synthetic mat · Singles & doubles', 130.0, '["AC","New net","Good lighting"]'),
    (16, 'Badminton',    'Court 2', 'Synthetic mat · Doubles preferred', 130.0, '["AC","Pro net"]'),
    (16, 'Badminton',    'Court 3 — Premium', 'Hardwood · Tournament',   190.0, '["AC","Pro lighting"]'),
    (16, 'Squash',       'Squash Court 1', 'Glass back · Singles',       170.0, '["AC","Viewing gallery"]'),
    (16, 'Squash',       'Squash Court 2', 'Standard · Doubles',         170.0, '["AC"]'),

    # SmashZone Srirangam (Trichy) — Badminton & Table Tennis
    (17, 'Badminton',    'Court A', 'Synthetic mat · Singles & doubles', 120.0, '["AC","Standard net"]'),
    (17, 'Badminton',    'Court B', 'Synthetic mat · Singles & doubles', 120.0, '["AC","New net"]'),
    (17, 'Badminton',    'Court C', 'Wooden floor · Doubles',            140.0, '["AC","Pro net"]'),
    (17, 'Table Tennis', 'TT Table 1', 'Butterfly table · Singles',     110.0, '["AC","Pro paddles"]'),
    (17, 'Table Tennis', 'TT Table 2', 'Standard table',                 100.0, '["AC"]'),

    # PlayPark KK Nagar (Trichy) — Badminton & Billiards
    (18, 'Badminton',    'Court 1', 'Synthetic mat · Singles',           110.0, '["Fan-cooled","Standard net"]'),
    (18, 'Badminton',    'Court 2', 'Synthetic mat · Doubles',           110.0, '["Fan-cooled"]'),
    (18, 'Badminton',    'Court 3', 'Synthetic mat · Singles & doubles', 120.0, '["AC","Standard net"]'),
    (18, 'Billiards',    'Table 1', 'Pool · 8-ball',                     170.0, '["Fan-cooled","Standard cues"]'),
    (18, 'Billiards',    'Table 2', 'Snooker · Full size',               190.0, '["Fan-cooled","Professional table"]'),

    # SportNest Ariyamangalam (Trichy) — Basketball & Badminton
    (19, 'Basketball',   'Court A', 'Full court · Hardwood',             370.0, '["AC","Shot clocks","Scoreboard"]'),
    (19, 'Basketball',   'Court B', 'Half court · Hardwood',             230.0, '["AC","Hoops"]'),
    (19, 'Badminton',    'Court 1', 'Synthetic mat · Singles & doubles', 130.0, '["AC","Pro net"]'),
    (19, 'Badminton',    'Court 2', 'Synthetic mat · Doubles',           130.0, '["AC","New net"]'),
    (19, 'Squash',       'Squash Court 1', 'Glass back · Singles',       165.0, '["AC","Viewing area"]'),

    # ActiveCourt Woraiyur (Trichy) — Table Tennis & Squash
    (20, 'Table Tennis', 'TT Table 1', 'Butterfly table · Singles',     115.0, '["AC","Pro paddles"]'),
    (20, 'Table Tennis', 'TT Table 2', 'Stiga table · Doubles',          115.0, '["AC"]'),
    (20, 'Table Tennis', 'TT Table 3', 'Standard table',                 100.0, '["AC"]'),
    (20, 'Squash',       'Squash Court 1', 'Standard · Singles',         165.0, '["AC"]'),
    (20, 'Squash',       'Squash Court 2', 'Standard · Doubles',         165.0, '["AC","Good lighting"]'),

    # CourtYard Anna Nagar (Madurai) — Badminton & Basketball
    (21, 'Badminton',    'Court 1', 'Synthetic mat · Singles & doubles', 130.0, '["AC","New net","Good lighting"]'),
    (21, 'Badminton',    'Court 2', 'Wooden floor · Doubles preferred',  140.0, '["AC","Pro net"]'),
    (21, 'Badminton',    'Court 3 — Premium', 'Hardwood · Tournament',   200.0, '["AC","Pro lighting"]'),
    (21, 'Basketball',   'Court A', 'Full court · Hardwood',             360.0, '["AC","Shot clocks","Scoreboard"]'),
    (21, 'Basketball',   'Court B', 'Half court · Hardwood',             220.0, '["AC","Hoops"]'),

    # SmashPoint KK Nagar (Madurai) — Badminton & Squash
    (22, 'Badminton',    'Court A', 'Synthetic mat · Singles & doubles', 125.0, '["AC","Standard net"]'),
    (22, 'Badminton',    'Court B', 'Synthetic mat · Singles & doubles', 125.0, '["AC","New net"]'),
    (22, 'Badminton',    'Court C', 'Wooden floor · Doubles',            145.0, '["AC","Pro net"]'),
    (22, 'Squash',       'Squash Court 1', 'Glass back · Singles',       170.0, '["AC","Viewing gallery"]'),
    (22, 'Squash',       'Squash Court 2', 'Standard · Doubles',         170.0, '["AC"]'),

    # PlayArena Bypass Rd (Madurai) — Table Tennis & Badminton
    (23, 'Table Tennis', 'TT Table 1', 'Butterfly table · Singles',     115.0, '["AC","Pro paddles"]'),
    (23, 'Table Tennis', 'TT Table 2', 'Stiga table · Doubles',          115.0, '["AC"]'),
    (23, 'Table Tennis', 'TT Table 3', 'Standard table',                 100.0, '["AC"]'),
    (23, 'Badminton',    'Court 1', 'Synthetic mat · Singles',           130.0, '["AC","Standard net"]'),
    (23, 'Badminton',    'Court 2', 'Synthetic mat · Doubles',           130.0, '["AC","New net"]'),

    # ArenaElite Thirunagar (Madurai) — Billiards & Badminton
    (24, 'Billiards',    'Table 1', 'Pool · 8-ball',                     175.0, '["Fan-cooled","Standard cues"]'),
    (24, 'Billiards',    'Table 2', 'Pool · 9-ball',                     175.0, '["Fan-cooled","Premium cues"]'),
    (24, 'Billiards',    'Table 3', 'Snooker · Full size',               195.0, '["Fan-cooled","Professional table"]'),
    (24, 'Badminton',    'Court 1', 'Synthetic mat · Singles',           115.0, '["Fan-cooled","Standard net"]'),
    (24, 'Badminton',    'Court 2', 'Synthetic mat · Doubles',           115.0, '["Fan-cooled"]'),

    # SportHub Vilangudi (Madurai) — Basketball & Squash
    (25, 'Basketball',   'Court A', 'Full court · Hardwood',             350.0, '["AC","Shot clocks","Scoreboard"]'),
    (25, 'Basketball',   'Court B', 'Half court · Hardwood',             220.0, '["AC","Hoops"]'),
    (25, 'Squash',       'Squash Court 1', 'Glass back · Singles',       165.0, '["AC","Viewing area"]'),
    (25, 'Squash',       'Squash Court 2', 'Standard · Doubles',         165.0, '["AC"]'),
    (25, 'Table Tennis', 'TT Table 1', 'Standard table',                 110.0, '["AC"]'),
]

SEED_OFFERS = [
    ('COURTFIRST', 'First Booking Discount',  '20% off your very first court booking.',
     'percent', 20.0,   0.0,  100.0, 1, '2025-01-01', '2025-12-31'),
    ('SAT25',      'Weekend Special',         '25% off all courts every Saturday.',
     'percent', 25.0,   0.0,  150.0, 1, '2025-01-01', '2025-12-31'),
    ('WELCOME10',  'New User Offer',          '₹30 off for new users on first booking.',
     'flat',    30.0, 100.0,  None,  1, '2025-01-01', '2025-12-31'),
]


# ── Main initialiser ──────────────────────────────────────────────────────────

def initialize_database():
    """
    Create tables and populate seed data.
    Safe to call multiple times — uses IF NOT EXISTS / INSERT OR IGNORE.
    """
    try:
        db_path = current_app.config['DATABASE_PATH']
    except RuntimeError:
        # Called outside app context (e.g. direct script execution)
        db_path = os.path.join(
            os.path.abspath(os.path.dirname(os.path.dirname(__file__))),
            'database', 'indoor_court.db'
        )

    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row

    # 1. Create schema
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    print("Database schema created.")

    # 2. Seed sports
    for (name, icon, desc, price) in SEED_SPORTS:
        conn.execute(
            "INSERT OR IGNORE INTO sports (name, icon, description, base_price) VALUES (?,?,?,?)",
            (name, icon, desc, price)
        )
    conn.commit()
    print(f"Seeded {len(SEED_SPORTS)} sports.")

    # 3. Seed venues
    for v in SEED_VENUES:
        conn.execute("""
            INSERT OR IGNORE INTO venues
                (name, address, area, city, pincode, latitude, longitude,
                 phone, email, open_time, close_time, rating, amenities, image)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, v)
    conn.commit()
    print(f"Seeded {len(SEED_VENUES)} venues.")

    # 4. Seed courts
    for (venue_idx, sport_name, court_name, court_type, price, amenities) in SEED_COURTS:
        venue_row = conn.execute(
            "SELECT id FROM venues WHERE id = ?", (venue_idx,)
        ).fetchone()
        sport_row = conn.execute(
            "SELECT id FROM sports WHERE name = ?", (sport_name,)
        ).fetchone()
        if venue_row and sport_row:
            conn.execute("""
                INSERT OR IGNORE INTO courts
                    (venue_id, sport_id, name, court_type, price_per_hour, amenities)
                VALUES (?,?,?,?,?,?)
            """, (venue_row['id'], sport_row['id'], court_name, court_type, price, amenities))
    conn.commit()
    print(f"Seeded {len(SEED_COURTS)} courts.")

    # 5. Seed offers
    for (code, title, desc, dtype, dval, min_amt, max_disc, ulimit, vfrom, vuntil) in SEED_OFFERS:
        conn.execute("""
            INSERT OR IGNORE INTO offers
                (code, title, description, discount_type, discount_value,
                 min_order_amt, max_discount, usage_limit, valid_from, valid_until)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (code, title, desc, dtype, dval, min_amt, max_disc, ulimit, vfrom, vuntil))
    conn.commit()
    print(f"Seeded {len(SEED_OFFERS)} offers.")

    conn.close()
    print("CourtBook database initialised successfully.")


if __name__ == '__main__':
    # Allow running directly: python database/init_db.py
    import sys
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

    from flask import Flask
    from config import DevelopmentConfig

    app = Flask(__name__, root_path=os.path.join(os.path.dirname(__file__), '..'))
    app.config.from_object(DevelopmentConfig)

    with app.app_context():
        initialize_database()
