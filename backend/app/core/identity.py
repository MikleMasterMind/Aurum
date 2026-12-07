"""Password hashing and request identity for the cabinet API."""
from contextvars import ContextVar
import hashlib
import hmac
from secrets import token_hex
from uuid import uuid4

from fastapi import HTTPException, Request
from sqlalchemy import func, select

from app.db.auth_tables import SESSIONS, USERS
from app.db.session import AsyncSessionLocal

COOKIE = "aurum_session"
current_token: ContextVar[str | None] = ContextVar("current_aurum_token", default=None)


def hash_password(password: str, salt: str | None = None) -> str:
    """Derive a salted scrypt hash in the format stored for cabinet passwords."""
    salt = salt or token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{digest.hex()}"


def matches(password: str, stored: str) -> bool:
    """Compare a password against its stored hash in constant time after derivation."""
    return hmac.compare_digest(hash_password(password, stored.split(":")[0]), stored)


def digest_token(token: str) -> str:
    """Hash a session token before using it as a database key."""
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_login(login: str) -> str:
    """Normalize a username and reject values outside the supported format."""
    login = login.strip().casefold()
    if not 1 <= len(login) <= 64 or "\x00" in login:
        raise ValueError("Invalid login")
    return login


async def create_owner(login: str, password: str):
    """Create the installation owner and bind the account to the existing public schema."""
    async with AsyncSessionLocal.begin() as session:
        await session.execute(
            USERS.insert().values(
                id=uuid4(), login=normalize_login(login), password_hash=hash_password(password),
                cabinet="public", owner=True, active=True,
            )
        )


async def authenticate(request: Request):
    """Resolve the session cookie to an active cabinet identity."""
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    async with AsyncSessionLocal() as session:
        query = (
            select(USERS.c.id, USERS.c.login, USERS.c.owner, USERS.c.cabinet)
            .select_from(SESSIONS.join(USERS))
            .where(
                SESSIONS.c.token_hash == digest_token(token),
                SESSIONS.c.expires > func.now(),
                USERS.c.active,
            )
        )
        return (await session.execute(query)).mappings().one_or_none()


def require_owner(request: Request):
    """Reject requests from identities without client administration privileges."""
    if not request.state.identity["owner"]:
        raise HTTPException(403, "Owner access required")
