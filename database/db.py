import sqlite3
import os
from flask import g, current_app


def _database_path():
    db_path = current_app.config['DATABASE_PATH']
    if db_path != ':memory:':
        db_dir = os.path.dirname(db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
    return db_path


def _open_connection(db_path):
    db = sqlite3.connect(
        db_path,
        detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
    )
    db.row_factory = sqlite3.Row          # rows behave like dicts
    if db_path != ':memory:':
        db.execute("PRAGMA journal_mode=WAL") # better concurrent reads
    db.execute("PRAGMA foreign_keys=ON")  # enforce FK constraints
    return db


def get_db():
    """
    Open a new database connection if there is none yet for the
    current application context, then return it.
    """
    if 'db' not in g:
        db_path = _database_path()
        try:
            g.db = _open_connection(db_path)
        except sqlite3.OperationalError:
            fallback_path = os.path.join(current_app.root_path, 'indoor_court.db')
            if os.path.abspath(db_path) == os.path.abspath(fallback_path):
                raise
            g.db = _open_connection(fallback_path)
    return g.db


def close_db(e=None):
    """Pop the database from the app context and close it."""
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_app(app):
    """Register database teardown with the Flask app."""
    app.teardown_appcontext(close_db)


# ── Query helpers ─────────────────────────────────────────────────────────────

def query_db(sql: str, args: tuple = (), one: bool = False):
    """
    Run a SELECT query and return one row or a list of rows.

    Usage:
        user  = query_db('SELECT * FROM users WHERE id = ?', (uid,), one=True)
        users = query_db('SELECT * FROM users')
    """
    cur = get_db().execute(sql, args)
    rv  = cur.fetchall()
    cur.close()
    return (rv[0] if rv else None) if one else rv


def execute_db(sql: str, args: tuple = ()) -> int:
    """
    Run an INSERT / UPDATE / DELETE statement and commit.
    Returns the last inserted row id (useful for INSERTs).

    Usage:
        new_id = execute_db('INSERT INTO users (name) VALUES (?)', ('Arjun',))
    """
    db  = get_db()
    cur = db.execute(sql, args)
    db.commit()
    last_id = cur.lastrowid
    cur.close()
    return last_id


def execute_many_db(sql: str, rows: list) -> None:
    """
    Run the same statement for multiple rows in a single transaction.
    Useful for bulk inserts (e.g. seeding sport / venue data).

    Usage:
        execute_many_db('INSERT INTO sports (name) VALUES (?)', [('Badminton',), ('Billiards',)])
    """
    db = get_db()
    db.executemany(sql, rows)
    db.commit()


def row_to_dict(row) -> dict | None:
    """Convert a sqlite3.Row to a plain dict (or None if row is None)."""
    return dict(row) if row else None


def rows_to_list(rows) -> list[dict]:
    """Convert a list of sqlite3.Row objects to a list of dicts."""
    return [dict(r) for r in rows]
