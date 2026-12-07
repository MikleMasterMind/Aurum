"""SQLAlchemy tables for installation-wide authentication."""
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, MetaData, Table, Text, Uuid

metadata = MetaData(schema="aurum_auth")

USERS = Table(
    "users", metadata,
    Column("id", Uuid, primary_key=True),
    Column("login", Text, nullable=False, unique=True),
    Column("password_hash", Text, nullable=False),
    Column("cabinet", Text, nullable=False, unique=True),
    Column("owner", Boolean, nullable=False),
    Column("active", Boolean, nullable=False),
    comment="Owner and client accounts with their credentials, cabinet schema, and access status.",
)

SESSIONS = Table(
    "sessions", metadata,
    Column("token_hash", Text, primary_key=True),
    Column("user_id", Uuid, ForeignKey("aurum_auth.users.id"), nullable=False),
    Column("expires", DateTime(timezone=True), nullable=False),
    comment="Hashed session tokens and expiration times for signed-in accounts.",
)

LOGIN_ATTEMPTS = Table(
    "login_attempts", metadata,
    Column("source", Text, primary_key=True),
    Column("attempts", Integer, nullable=False),
    Column("expires", DateTime(timezone=True), nullable=False),
    comment="Per-source sign-in counters and expiration times for the rate-limit window.",
)
