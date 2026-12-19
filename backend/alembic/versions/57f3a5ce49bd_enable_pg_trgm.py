"""Install trigram similarity once for all cabinets."""
from alembic import op

revision = "57f3a5ce49bd"
down_revision = "ab20d149bf01"
branch_labels = None
depends_on = None


def upgrade():
    if not op.get_context().config.attributes.get("cabinet_schema"):
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public")


def downgrade():
    # The extension may predate Aurum or still serve another cabinet.
    pass
