"""caller_limit: what started a flow run, job or schedule may do (DEC-161)

Revision ID: 0023
Revises: 0022
Create Date: 2027-01-02

Adds a nullable ``caller_limit`` JSON column to ``flow_runs``, ``job_logs`` and
``nodus_scheduled_jobs``. NULL means not limited, so existing rows behave as before.

Fresh-database safety (ALEMBIC-FRESH-DB-1): on a blank deployment the tables may not exist yet when
this runs; each is skipped then, and create_all builds it from the ORM model.
"""

from alembic import op


revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_TABLES = ("flow_runs", "job_logs", "nodus_scheduled_jobs")


def _alter(table: str, action: str) -> None:
    op.execute(
        f"""
        DO $$ BEGIN
          IF EXISTS (
            SELECT 1 FROM pg_catalog.pg_tables
            WHERE tablename='{table}' AND schemaname='public'
          ) THEN
            ALTER TABLE {table} {action};
          END IF;
        END $$
        """
    )


def upgrade() -> None:
    for table in _TABLES:
        _alter(table, "ADD COLUMN IF NOT EXISTS caller_limit JSON")


def downgrade() -> None:
    for table in _TABLES:
        _alter(table, "DROP COLUMN IF EXISTS caller_limit")
