"""MongoDB connection, configured from backend/.env.

Each signed-in user gets a database of their own, so profiles, instruments, transactions
and cash can't mix between people. The first account uses the original database
(DB_NAME), so everything saved before login existed is theirs without moving any data.
"""
import os
import threading
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from fastapi import HTTPException, Request
from pymongo import MongoClient
from pymongo.database import Database

from app.auth import SessionUser, session_user

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@lru_cache(maxsize=1)
def _client() -> MongoClient:
    return MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)


def _original() -> Database:
    return _client()[os.environ["DB_NAME"]]


_ready: set = set()
_ready_lock = threading.Lock()


def db_for_user(user: SessionUser) -> Database:
    """The first account gets the original database; everyone else gets their own."""
    if user.first:
        return _original()
    db = _client()[f"{os.environ['DB_NAME']}_u_{user.user_id}"]
    if db.name not in _ready:
        with _ready_lock:
            if db.name not in _ready:
                from app import profiles  # imported here: profiles imports this module

                profiles.migrate(db, name="Me")  # a new user starts with one empty profile
                _ready.add(db.name)
    return db


def get_db(request: Request = None) -> Database:
    """Scripts call get_db() and get the original database. As a route dependency it
    is also the login check: every /api/ request needs a valid session and runs against
    that user's database. The health check and the frontend files stay open.

    main.py attaches this to the whole app, which is what protects routes that never
    touch the database themselves (FX, symbol check)."""
    if request is None:
        return _original()
    path = request.url.path
    if not path.startswith("/api/") or path == "/api/health":
        return _original()
    user = session_user(request)
    if user is None:
        raise HTTPException(401, "Not signed in.")
    return db_for_user(user)
