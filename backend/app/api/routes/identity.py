"""Session and client administration endpoints."""
from datetime import timedelta
from ipaddress import ip_address
from secrets import token_urlsafe
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateSchema
from starlette.concurrency import run_in_threadpool

from app.core.identity import COOKIE, digest_token, hash_password, matches, normalize_login, require_owner
from app.db.auth_tables import LOGIN_ATTEMPTS, SESSIONS, USERS
from app.db.cabinets import upgrade_cabinet
from app.db.seed import seed_default_account, seed_default_app_settings, seed_default_categories
from app.db.session import AsyncSessionLocal, engine

router = APIRouter()
clients = APIRouter(prefix="/clients", dependencies=[Depends(require_owner)])
DUMMY_HASH = hash_password("placeholder")
LOGIN_ATTEMPT_LIMIT = 20


class Login(BaseModel):
    """Username input shared by sign-in and client creation."""
    login: str = Field(min_length=1, max_length=64)


class Credentials(Login):
    """Username and password submitted to sign in."""
    password: str = Field(min_length=1, max_length=256)


class PasswordChange(BaseModel):
    """Current password and replacement submitted by a signed-in user."""
    current_password: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=12, max_length=256)


class ClientStatus(BaseModel):
    """Requested access state for an existing client."""
    active: bool


def public_identity(identity):
    """Return the identity fields that can be sent to the browser."""
    return {key: identity[key] for key in ("id", "login", "owner")}


@router.get("/auth/me")
async def me(request: Request):
    """Return the identity associated with the current session."""
    return public_identity(request.state.identity)


@router.post("/auth/login")
async def login(payload: Credentials, request: Request, response: Response):
    """Rate-limit sign-in, verify credentials, and issue a new session cookie."""
    source = request.client.host if request.client else "unknown"
    proxy_source = request.headers.get("x-real-ip")
    if proxy_source:
        try:
            source = str(ip_address(proxy_source))
        except ValueError:
            pass
    attempt = insert(LOGIN_ATTEMPTS).values(
        source=source,
        attempts=1,
        expires=func.now() + timedelta(minutes=1),
    )
    columns = LOGIN_ATTEMPTS.c
    expired = columns.expires <= func.now()
    increment = attempt.on_conflict_do_update(
        index_elements=[columns.source],
        set_={
            columns.attempts: case(
                (expired, 1),
                else_=func.least(columns.attempts + 1, LOGIN_ATTEMPT_LIMIT + 1),
            ),
            columns.expires: case((expired, attempt.excluded.expires), else_=columns.expires),
        },
    ).returning(columns.attempts)
    async with AsyncSessionLocal.begin() as session:
        count = (await session.execute(increment)).scalar_one()
    if count > LOGIN_ATTEMPT_LIMIT:
        raise HTTPException(429, "Too many login attempts")
    try:
        name = normalize_login(payload.login)
    except ValueError as exc:
        raise HTTPException(401, "Invalid credentials") from exc
    token = token_urlsafe(32)
    async with AsyncSessionLocal.begin() as session:
        query = (
            select(USERS.c.id, USERS.c.login, USERS.c.owner, USERS.c.password_hash)
            .where(USERS.c.login == name, USERS.c.active)
            .with_for_update()
        )
        user = (await session.execute(query)).mappings().one_or_none()
        valid = await run_in_threadpool(matches, payload.password, user["password_hash"] if user else DUMMY_HASH)
        if not user or not valid:
            raise HTTPException(401, "Invalid credentials")
        old_token = digest_token(request.cookies.get(COOKIE, ""))
        await session.execute(
            SESSIONS.delete().where(or_(SESSIONS.c.expires <= func.now(), SESSIONS.c.token_hash == old_token))
        )
        await session.execute(
            SESSIONS.insert().values(
                token_hash=digest_token(token), user_id=user["id"], expires=func.now() + timedelta(hours=12),
            )
        )
    response.set_cookie(COOKIE, token, httponly=True, secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https",
                        samesite="lax", max_age=43200)
    return public_identity(user)


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, response: Response):
    """Revoke the current session and expire its browser cookie."""
    async with AsyncSessionLocal.begin() as session:
        await session.execute(
            SESSIONS.delete().where(SESSIONS.c.token_hash == digest_token(request.cookies.get(COOKIE, "")))
        )
    response.delete_cookie(COOKIE)


@router.post("/auth/password", status_code=204)
async def change_password(payload: PasswordChange, request: Request):
    """Verify and replace the password, keeping only the current session."""
    user_id = request.state.identity["id"]
    async with AsyncSessionLocal.begin() as session:
        stored = await session.scalar(
            select(USERS.c.password_hash).where(USERS.c.id == user_id, USERS.c.active).with_for_update()
        )
        if stored is None or not await run_in_threadpool(matches, payload.current_password, stored):
            raise HTTPException(400, "Invalid current password")
        password_hash = await run_in_threadpool(hash_password, payload.password)
        await session.execute(USERS.update().where(USERS.c.id == user_id).values(password_hash=password_hash))
        await session.execute(
            SESSIONS.delete().where(
                SESSIONS.c.user_id == user_id,
                SESSIONS.c.token_hash != digest_token(request.cookies[COOKIE]),
            )
        )


@clients.get("")
async def list_clients():
    """Return client accounts and their access state for the owner."""
    async with AsyncSessionLocal() as session:
        rows = await session.execute(
            select(USERS.c.id, USERS.c.login, USERS.c.active).where(~USERS.c.owner).order_by(USERS.c.login)
        )
        return [dict(row) for row in rows.mappings()]


@clients.post("", status_code=201)
async def create_client(payload: Login):
    """Provision a client schema with starter data and return its initial password."""
    try:
        name = normalize_login(payload.login)
    except ValueError as exc:
        raise HTTPException(422, "Invalid login") from exc
    user_id = uuid4()
    schema = f"cabinet_{user_id.hex}"
    password = token_urlsafe(18)
    password_hash = await run_in_threadpool(hash_password, password)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                USERS.insert().values(
                    id=user_id, login=name, password_hash=password_hash, cabinet=schema, owner=False, active=True,
                )
            )
            await connection.execute(CreateSchema(schema))
            await connection.run_sync(upgrade_cabinet, schema)
            async with AsyncSessionLocal(bind=connection) as session:
                await seed_default_categories(session)
                await seed_default_account(session)
                await seed_default_app_settings(session)
    except IntegrityError as exc:
        raise HTTPException(409, "Login already exists") from exc
    return {"id": user_id, "login": name, "active": True, "password": password}


@clients.patch("/{user_id}", status_code=204)
async def set_status(user_id: UUID, payload: ClientStatus):
    """Block or restore client access and revoke sessions when blocking."""
    async with AsyncSessionLocal.begin() as session:
        row = await session.scalar(
            USERS.update().where(USERS.c.id == user_id, ~USERS.c.owner)
            .values(active=payload.active).returning(USERS.c.id)
        )
        if row is None:
            raise HTTPException(404, "Client not found")
        if not payload.active:
            await session.execute(SESSIONS.delete().where(SESSIONS.c.user_id == user_id))


@clients.post("/{user_id}/password")
async def reset_password(user_id: UUID):
    """Issue a new client password and revoke all sessions for that client."""
    password = token_urlsafe(18)
    async with AsyncSessionLocal.begin() as session:
        password_hash = await run_in_threadpool(hash_password, password)
        row = await session.scalar(
            USERS.update().where(USERS.c.id == user_id, ~USERS.c.owner)
            .values(password_hash=password_hash).returning(USERS.c.id)
        )
        if row is None:
            raise HTTPException(404, "Client not found")
        await session.execute(SESSIONS.delete().where(SESSIONS.c.user_id == user_id))
    return {"password": password}


router.include_router(clients)
