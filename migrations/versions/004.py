from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute(
        "ALTER TABLE cases ADD COLUMN updated timestamptz NOT NULL DEFAULT now()"
    )
    op.execute("ALTER TABLE operations ADD COLUMN finished timestamptz")
    op.execute("""UPDATE operations o SET finished=(SELECT min(at) FROM timeline l
    WHERE l.case_id=o.case_id AND l.seq>o.consent AND l.kind='verified'
    AND NOT EXISTS(SELECT 1 FROM operations later WHERE later.case_id=o.case_id AND later.consent>o.consent AND later.consent<l.seq))
    WHERE o.state='verified'""")


def downgrade():
    op.execute("ALTER TABLE cases DROP COLUMN updated")
    op.execute("ALTER TABLE operations DROP COLUMN finished")
