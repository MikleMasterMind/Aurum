"""Database routing for authenticated cabinets."""
import re

from alembic import command
from alembic.config import Config
from sqlalchemy import event, func, select

from app.db.auth_tables import USERS
from app.db.session import AsyncSessionLocal, engine


def cabinet_session(schema: str):
    """Return a session bound to the authenticated cabinet's schema."""
    if not re.fullmatch(r"public|cabinet_[0-9a-f]{32}", schema):
        raise ValueError("Invalid cabinet schema")
    return AsyncSessionLocal(bind=engine.execution_options(cabinet_schema=schema))


@event.listens_for(engine.sync_engine, "begin")
def cabinet_search_path(connection):
    """Select the cabinet schema only for the lifetime of the transaction."""
    schema = connection.get_execution_options().get("cabinet_schema")
    if schema:
        connection.execute(select(func.set_config("search_path", schema, True)))


def upgrade_cabinet(connection, schema: str):
    """Run the financial migration chain in a validated client schema."""
    if not re.fullmatch(r"cabinet_[0-9a-f]{32}", schema):
        raise ValueError("Invalid client schema")
    config = Config("alembic.ini")
    config.attributes.update(connection=connection, cabinet_schema=schema)
    command.upgrade(config, "head")


async def upgrade_clients():
    """Upgrade all registered client schemas before the API accepts traffic."""
    async with engine.begin() as connection:
        schemas = await connection.scalars(select(USERS.c.cabinet).where(~USERS.c.owner).order_by(USERS.c.cabinet))
        for schema in schemas:
            await connection.run_sync(upgrade_cabinet, schema)
