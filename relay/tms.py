import random
import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from email.utils import parsedate_to_datetime
from uuid import UUID

import httpx

from .store import fingerprint

BASE = "https://d2fx6o52qv8n2b.cloudfront.net/v1/"


class Uncertain(Exception):
    pass


class Rejected(Exception):
    pass


def segment(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise Rejected()
    return value


def delay(value: str) -> float:
    try:
        return max(0, float(value))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError, OverflowError):
            return 0


class Budget:
    def __init__(self, clock=time.monotonic, sleep=time.sleep):
        self.clock, self.sleep = clock, sleep
        self.lock = threading.Lock()
        self.ready = self.background = 0.0

    def wait(self, background: bool):
        while True:
            with self.lock:
                now = self.clock()
                left = max(self.ready, self.background if background else 0) - now
                if left <= 0:
                    self.ready = now + 2.1
                    if background:
                        self.background = now + 2.6
                    return
                if left > 30:
                    raise Uncertain()
            self.sleep(left)

    def pause(self, seconds: float):
        with self.lock:
            self.ready = max(self.ready, self.clock() + seconds)


budgets: dict[str, Budget] = defaultdict(Budget)
client = httpx.Client(
    timeout=httpx.Timeout(10, connect=4), trust_env=False, follow_redirects=False
)


class TMS:
    def __init__(self, token: str, send=client.request, budget=None):
        self.headers = {"Authorization": "Bearer " + token}
        self.budget = budget or budgets[fingerprint(token)]
        self.send = send
        self.on_attempt: Callable[[int], None] | None = None
        self.total = None
        self.duplicates = 0

    def request(
        self,
        path: str,
        params=None,
        body=None,
        op: UUID | None = None,
        background=False,
    ) -> dict:
        headers = self.headers.copy()
        if body is not None:
            if not isinstance(op, UUID):
                raise ValueError("Operation ID required")
            headers["Idempotency-Key"] = str(op)
        for attempt in range(4):
            self.budget.wait(background)
            if body is not None and self.on_attempt:
                self.on_attempt(attempt + 1)
            try:
                r = self.send(
                    "POST" if body is not None else "GET",
                    BASE + path,
                    params=params,
                    json=body,
                    headers=headers,
                )
                if r.is_success:
                    obj = r.json()
                    if isinstance(obj, dict):
                        return obj
                    raise Uncertain()
                if r.status_code == 429:
                    self.budget.pause(delay(r.headers.get("Retry-After", "")))
                elif r.status_code in (408, 409) or r.status_code >= 500:
                    if body is not None:
                        raise Uncertain()
                else:
                    raise Rejected(r.status_code)
            except (httpx.HTTPError, ValueError):
                if body is not None:
                    raise Uncertain() from None
            self.budget.pause(random.uniform(0.1, 0.5 * 2**attempt))
        raise Uncertain()

    def pages(self, awb: str | None = None):
        page = 1
        seen: set[int] = set()
        ids = set()
        while page is not None:
            if type(page) is not int or page < 1 or page in seen:
                raise Uncertain()
            seen.add(page)
            query = dict(status="open", page=page, per_page=50)
            if awb:
                query["awb"] = segment(awb)
            result = self.request("ndr", query, background=not awb)
            self.total = result.get("total")
            batch = []
            for e in result["data"]:
                if awb and e["awb"] != awb:
                    continue
                if e["ndr_id"] in ids:
                    self.duplicates += 1
                    continue
                ids.add(e["ndr_id"])
                batch.append(e)
            yield batch
            page = result["next_page"]

    def shipment(self, awb: str) -> dict:
        s = self.request("shipments/" + segment(awb))
        if s.get("awb") != awb or not isinstance(s.get("timeline"), list):
            raise Uncertain()
        return s

    def serves(self, pin: str) -> bool:
        if not re.fullmatch("[1-9][0-9]{5}", pin):
            return False
        r = self.request("pincodes/" + pin)
        if not all(type(r.get(k)) is bool for k in ("valid", "serviceable")):
            raise Uncertain()
        return r["valid"] and r["serviceable"]

    def mutate(self, awb: str, path: str, payload: dict, op: UUID):
        if path not in ("reattempt", "address", "payment-mode", "rto", "opt-out"):
            raise Rejected()
        return self.request(
            "shipments/" + segment(awb) + "/" + path, body=payload, op=op
        )

    def book(self, awb: str, payload: dict, op: UUID):
        return self.request(
            "shipments/" + segment(awb) + "/reattempt", body=payload, op=op
        )
