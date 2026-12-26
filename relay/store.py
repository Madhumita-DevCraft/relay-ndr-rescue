import hmac
import json
import os
import secrets

from cryptography.fernet import Fernet
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

key = os.environ["RELAY_KEY"].encode()
cipher = Fernet(key)
engine = create_engine(
    os.environ["DATABASE_URL"], hide_parameters=True, pool_pre_ping=True
)
if engine.dialect.name != "postgresql":
    raise RuntimeError("PostgreSQL required")


def seal(data: object) -> bytes:
    return cipher.encrypt(json.dumps(data).encode())


def unseal(blob: bytes):
    return json.loads(cipher.decrypt(blob))


def fingerprint(value: str) -> str:
    return hmac.digest(key, value.encode(), "sha256").hex()


def run(db: Connection, sql: str, **args):
    return db.execute(text(sql), args)


def expire_credentials() -> None:
    with engine.begin() as db:
        run(
            db,
            """UPDATE tenants SET credential=NULL WHERE expires<=now()
        AND credential IS NOT NULL AND NOT EXISTS
        (SELECT 1 FROM cases c JOIN operations o ON o.case_id=c.id WHERE c.tenant=tenants.id AND o.state IN ('pending','uncertain'))""",
        )


def register(token: str) -> str:
    tenant = fingerprint(token)
    with engine.begin() as db:
        run(
            db,
            """INSERT INTO tenants VALUES(:t,:k,now()+interval '24 hours')
        ON CONFLICT(id) DO UPDATE SET credential=excluded.credential,expires=excluded.expires""",
            t=tenant,
            k=seal(token),
        )
    return tenant


def ingest(tenant: str, events: list[dict]) -> dict[str, str]:
    unique = {fingerprint(e["ndr_id"]): e for e in events}
    if not unique:
        return {}
    args: dict[str, object] = {"t": tenant}
    values = []
    for i, (ident, e) in enumerate(unique.items()):
        args.update(
            {
                f"a{i}": fingerprint(e["awb"]),
                f"n{i}": ident,
                f"s{i}": seal(e),
                f"i{i}": secrets.token_urlsafe(32),
            }
        )
        values.append(f"(:t,:n{i},:a{i},:s{i},:i{i})")
    with engine.begin() as db:
        run(
            db,
            "INSERT INTO shipments(tenant,awb) VALUES "
            + ",".join(f"(:t,:a{i})" for i in range(len(values)))
            + " ON CONFLICT DO NOTHING",
            **args,
        )
        result = run(
            db,
            "INSERT INTO cases(tenant,ndr,awb,source,id) VALUES "
            + ",".join(values)
            + """
            ON CONFLICT(tenant,ndr) DO UPDATE SET source=excluded.source,updated=now()
            WHERE cases.awb=excluded.awb RETURNING ndr,id""",
            **args,
        )
        ids = {r.ndr: r.id for r in result}
        if ids.keys() != unique.keys():
            raise ValueError("Shipment conflict")
        return ids
