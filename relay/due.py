"""One-shot job for hosts where the web process may idle.

Only local timeline effects run here. Courier dispatch and polling stay with
the single API process so they share the same per-key request budget.
"""

from datetime import datetime, timezone

from .jobs import timers
from .store import expire_credentials


def main():
    timers(datetime.now(timezone.utc))
    expire_credentials()


if __name__ == "__main__":
    main()
