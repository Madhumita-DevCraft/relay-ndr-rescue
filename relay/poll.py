"""Run from page one. Only one process may use a key at a time."""

import os

from .store import ingest, register
from .tms import TMS, Uncertain


def poll(token: str):
    tms = TMS(token)
    tenant = register(token)
    for scan in range(3):
        ids = {}
        pages = 0
        for batch in tms.pages():
            ids.update(ingest(tenant, batch))
            pages += 1
        print(
            dict(
                scan=scan + 1,
                pages=pages,
                unique=len(ids),
                total=tms.total,
                duplicates=tms.duplicates,
            ),
            flush=True,
        )
        if len(ids) == tms.total:
            return ids
    raise Uncertain()


if __name__ == "__main__":
    poll(os.environ["TMS_KEY"])
