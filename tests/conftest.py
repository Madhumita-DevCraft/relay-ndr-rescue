"""Keep simulated operations out of any worker's database."""

from relay.store import engine

if engine.url.database != "relay_test":
    raise RuntimeError(
        "Run tests in a dedicated database named relay_test. See README."
    )
