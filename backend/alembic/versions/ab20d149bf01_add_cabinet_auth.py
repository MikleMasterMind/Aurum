"""Add the installation-wide cabinet registry."""
from alembic import op
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Text, Uuid, column
from sqlalchemy.schema import CreateSchema

revision = "ab20d149bf01"
down_revision = "ffb31e54472e"
branch_labels = None
depends_on = None

AUTH_SCHEMA = "aurum_auth"


def upgrade():
    """Create the authentication registry once for the entire installation."""
    if op.get_context().config.attributes.get("cabinet_schema"):
        return
    op.execute(CreateSchema(AUTH_SCHEMA))
    op.create_table(
        "users",
        Column("id", Uuid, primary_key=True),
        Column("login", Text, nullable=False, unique=True),
        Column("password_hash", Text, nullable=False),
        Column("cabinet", Text, nullable=False, unique=True),
        Column("owner", Boolean, nullable=False),
        Column("active", Boolean, nullable=False),
        comment="Owner and client accounts with their credentials, cabinet schema, and access status.",
        schema=AUTH_SCHEMA,
    )
    op.create_index(
        "one_owner", "users", ["owner"], unique=True,
        schema=AUTH_SCHEMA, postgresql_where=column("owner", Boolean),
    )
    op.create_table(
        "sessions",
        Column("token_hash", Text, primary_key=True),
        Column("user_id", Uuid, ForeignKey("aurum_auth.users.id"), nullable=False),
        Column("expires", DateTime(timezone=True), nullable=False),
        comment="Hashed session tokens and expiration times for signed-in accounts.",
        schema=AUTH_SCHEMA,
    )
    op.create_table(
        "login_attempts",
        Column("source", Text, primary_key=True),
        Column("attempts", Integer, nullable=False),
        Column("expires", DateTime(timezone=True), nullable=False),
        comment="Per-source sign-in counters and expiration times for the rate-limit window.",
        schema=AUTH_SCHEMA,
    )


def downgrade():
    """Require restoration of a pre-upgrade backup to remove the registry."""
    if not op.get_context().config.attributes.get("cabinet_schema"):
        raise RuntimeError("Restore a pre-upgrade backup to remove cabinet authentication")
