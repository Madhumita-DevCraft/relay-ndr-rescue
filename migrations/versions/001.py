from alembic import op

revision = "001"
down_revision = None


def upgrade():
    for statement in [
        "\n    CREATE TABLE tenants(id text PRIMARY KEY, credential bytea, expires timestamptz)",
        "\n    CREATE TABLE shipments(tenant text REFERENCES tenants, awb text, snapshot bytea, PRIMARY KEY(tenant,awb))",
        "\n    CREATE TABLE cases(tenant text, ndr text, awb text NOT NULL, source bytea NOT NULL,\n      id text UNIQUE NOT NULL, state text NOT NULL DEFAULT 'new', revision integer NOT NULL DEFAULT 0,\n      proposal bytea, FOREIGN KEY(tenant,awb) REFERENCES shipments, PRIMARY KEY(tenant,ndr))",
        "\n    CREATE INDEX by_shipment ON cases(tenant,awb)",
        "\n    CREATE TABLE timeline(seq bigserial PRIMARY KEY, case_id text NOT NULL REFERENCES cases(id),\n      at timestamptz DEFAULT now(), kind text NOT NULL, content bytea)",
        "\n    CREATE INDEX by_case ON timeline(case_id,seq)",
        "\n    CREATE TABLE operations(id uuid PRIMARY KEY, case_id text NOT NULL REFERENCES cases(id),\n      revision integer NOT NULL, action text NOT NULL, consent bigint NOT NULL REFERENCES timeline,\n      prior bytea NOT NULL, payload bytea NOT NULL, state text NOT NULL DEFAULT 'pending',\n      UNIQUE(case_id,revision,action))\n    ",
    ]:
        op.execute(statement)


def downgrade():
    op.execute("DROP TABLE operations,timeline,cases,shipments,tenants")
