from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    for sql in [
        """ALTER TABLE cases ADD COLUMN channel text NOT NULL DEFAULT 'import',
        ADD COLUMN ref uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
        ADD COLUMN created timestamptz NOT NULL DEFAULT now()""",
        "UPDATE cases SET channel='eval' WHERE state!='new'",
        """CREATE TABLE operators(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),tenant text REFERENCES tenants,role text NOT NULL,UNIQUE(tenant,role))""",
        """CREATE TABLE sessions(token text PRIMARY KEY, tenant text REFERENCES tenants NOT NULL, operator uuid REFERENCES operators,
         case_id text REFERENCES cases(id), expires timestamptz NOT NULL, CHECK ((operator IS NULL) <> (case_id IS NULL)))""",
        """CREATE TABLE brands(tenant text REFERENCES tenants,brand text,policy jsonb NOT NULL, PRIMARY KEY(tenant,brand))""",
        """CREATE TABLE demo_parcels(tenant text REFERENCES tenants,awb text,source bytea NOT NULL, snapshot bytea NOT NULL, PRIMARY KEY(tenant,awb))""",
        "CREATE TABLE demo_effects(id uuid PRIMARY KEY)",
        "CREATE INDEX case_channel ON cases(tenant,channel)",
    ]:
        op.execute(sql)


def downgrade():
    op.execute("DROP TABLE sessions,operators,brands,demo_parcels,demo_effects")
    op.execute(
        "ALTER TABLE cases DROP COLUMN channel,DROP COLUMN ref,DROP COLUMN created"
    )
