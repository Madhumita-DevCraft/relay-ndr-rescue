from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    for sql in [
        "ALTER TABLE cases ADD COLUMN lang text NOT NULL DEFAULT 'en', ADD COLUMN customer text, ADD COLUMN owner text NOT NULL DEFAULT 'bot'",
        "CREATE INDEX by_customer ON cases(tenant,customer)",
        "CREATE TABLE suppressions(tenant text REFERENCES tenants, customer text, created timestamptz DEFAULT now(), PRIMARY KEY(tenant,customer))",
        """CREATE TABLE jobs(case_id text REFERENCES cases(id), kind text, revision integer NOT NULL,
      due timestamptz NOT NULL, state text NOT NULL DEFAULT 'pending', PRIMARY KEY(case_id,kind))""",
        "CREATE INDEX due_jobs ON jobs(due) WHERE state='pending'",
        """ALTER TABLE operations ADD COLUMN lease timestamptz DEFAULT now(), ADD COLUMN attempts int NOT NULL DEFAULT 0""",
        "CREATE INDEX unfinished ON operations(lease) WHERE state IN ('pending','uncertain')",
        "UPDATE cases SET state='review' WHERE state='offered'",
    ]:
        op.execute(sql)


def downgrade():
    op.execute("DROP TABLE jobs,suppressions")
    op.execute("ALTER TABLE operations DROP COLUMN lease,DROP COLUMN attempts")
    op.execute(
        "ALTER TABLE cases DROP COLUMN lang,DROP COLUMN customer,DROP COLUMN owner"
    )
