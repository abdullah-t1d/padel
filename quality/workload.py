"""Performance and reliability measurements over real HTTP requests.

1. Performance: each page is requested repeatedly against a database filled
   with the demonstration data; response times are recorded.
2. Reliability: several client threads send a randomised mix of valid,
   invalid, conflicting and duplicate operations at the same time. A failure
   is any 5xx response, connection error or response whose status is not one
   of the documented outcomes for that operation. Afterwards the integrity
   audit checks every booking and payment invariant.

Results depend on the machine; the environment is recorded with them.
"""

import http.client
import os
import random
import re
import shutil
import statistics
import tempfile
import threading
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from padel_desk import analytics, db, seed
from padel_desk.web.server import make_server

from . import common

PAGES = ["/", "/courts", "/bookings/new", "/bookings", "/bookings?status=confirmed&payment=paid",
         "/bookings/1", "/payments", "/reports", "/quality"]
PAGE_REPEATS = 40
THREADS = 8
OPERATIONS_PER_THREAD = 75
SEED = 2026

EXPECTED = {
    "create_valid": {303, 409},       # created, or rejected because the slot is taken
    "create_invalid": {400},          # validation error page
    # 409 = overlap rejected. "skipped": the target was already cancelled, so no
    # request was sent. "released": the target was cancelled concurrently, so the
    # new booking was legitimately accepted (the overlap audit confirms this).
    "create_conflict": {409, "skipped", "released"},
    "pay": {303},                     # success or a clear error message via redirect
    "pay_duplicate": {303},
    "cancel": {303},
    "edit": {303, 400, 409},
    "view": {200},
}


class Client:
    def __init__(self, port):
        self.port = port

    def call(self, method, path, form=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        body = urlencode(form) if form is not None else None
        headers = {"Content-Type": "application/x-www-form-urlencoded"} if body else {}
        started = time.perf_counter()
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            payload = response.read()
            return response.status, response.getheader("Location") or "", payload, \
                (time.perf_counter() - started) * 1000
        finally:
            conn.close()


def percentile(values, pct):
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round(pct / 100 * len(ordered) + 0.5) - 1))
    return ordered[index]


def describe(samples):
    return {"requests": len(samples), "mean_ms": round(statistics.mean(samples), 2),
            "median_ms": round(statistics.median(samples), 2),
            "p95_ms": round(percentile(samples, 95), 2), "max_ms": round(max(samples), 2)}


def measure_pages(client):
    results = {}
    for path in PAGES:
        for _ in range(3):
            client.call("GET", path)  # warm-up
        samples = []
        for _ in range(PAGE_REPEATS):
            status, _, _, ms = client.call("GET", path)
            if status != 200:
                raise RuntimeError(f"{path} returned {status}")
            samples.append(ms)
        results[path] = describe(samples)
    return results


def measure_booking_creation(client, today):
    samples = []
    for i in range(PAGE_REPEATS):
        form = {"customer_name": "Timing Test", "phone": "0550000000", "court_id": str(1 + i % 4),
                "booking_date": (today + timedelta(days=40 + i // 16)).isoformat(),
                "start_hour": str(8 + (i // 4) % 4 * 4), "duration": "1", "notes": ""}
        status, _, _, ms = client.call("POST", "/bookings", form)
        if status != 303:
            raise RuntimeError(f"booking creation returned {status}")
        samples.append(ms)
    return describe(samples)


def random_operation(rng, client, today, booking_ids, lock):
    day = (today + timedelta(days=rng.randint(1, 20))).isoformat()
    choice = rng.random()
    with lock:
        known = list(booking_ids)
        created = [b for b in known if b > SEEDED_MAX_ID[0]]
    if choice < 0.35:
        kind = "create_valid"
        form = {"customer_name": "Load Test", "phone": "0551112233",
                "court_id": str(rng.randint(1, 4)), "booking_date": day,
                "start_hour": str(rng.randint(8, 21)), "duration": str(rng.randint(1, 3))}
        status, location, _, _ = client.call("POST", "/bookings", form)
        match = re.search(r"/bookings/(\d+)", location)
        if match:
            with lock:
                booking_ids.append(int(match.group(1)))
        return kind, status
    if choice < 0.45:
        form = {"customer_name": rng.choice(["", "X", "<script>", "A" * 80]),
                "phone": rng.choice(["", "123", "abc"]), "court_id": rng.choice(["", "x", "99"]),
                "booking_date": rng.choice(["", "2020-01-01", "31/12/2030"]),
                "start_hour": rng.choice(["", "-1", "30"]), "duration": rng.choice(["0", "9", ""])}
        return "create_invalid", client.call("POST", "/bookings", form)[0]
    if choice < 0.55 and created:
        return "create_conflict", _conflict(client, rng.choice(created))
    if choice < 0.70 and known:
        target = rng.choice(known)
        kind = "pay_duplicate" if rng.random() < 0.3 else "pay"
        return kind, client.call("POST", f"/bookings/{target}/pay",
                                 {"method": rng.choice(["cash", "card", "transfer"])})[0]
    if choice < 0.80 and known:
        return "cancel", client.call("POST", f"/bookings/{rng.choice(known)}/cancel", {})[0]
    if choice < 0.88 and known:
        form = {"customer_name": "Edited Load", "phone": "0551112233",
                "court_id": str(rng.randint(1, 4)), "booking_date": day,
                "start_hour": str(rng.randint(8, 21)), "duration": str(rng.randint(1, 3))}
        return "edit", client.call("POST", f"/bookings/{rng.choice(known)}/edit", form)[0]
    return "view", client.call("GET", rng.choice(PAGES[:5] + ["/payments", "/reports"]))[0]


def _conflict(client, booking_id):
    """Try to book exactly the slot of an existing booking (409 if confirmed)."""
    page = client.call("GET", f"/bookings/{booking_id}")[2].decode("utf-8")
    if "badge-ok'>Confirmed" not in page:
        return "skipped"  # cancelled meanwhile; nothing to conflict with
    court = re.search(r"<dt>Court</dt><dd>Court 0(\d)", page).group(1)
    day = re.search(r"<dt>Date</dt><dd>([\d-]+)", page).group(1)
    start = re.search(r"<dt>Time</dt><dd>(\d\d):00", page).group(1)
    form = {"customer_name": "Conflict Test", "phone": "0551112233", "court_id": court,
            "booking_date": day, "start_hour": str(int(start)), "duration": "1"}
    status = client.call("POST", "/bookings", form)[0]
    if status == 303:
        page = client.call("GET", f"/bookings/{booking_id}")[2].decode("utf-8")
        if "badge-ok'>Confirmed" not in page:
            return "released"  # the original booking was cancelled concurrently
    return status


SEEDED_MAX_ID = [0]


def reliability_run(client, today, seeded):
    SEEDED_MAX_ID[0] = seeded
    booking_ids, lock = list(range(1, seeded + 1)), threading.Lock()
    records = []
    record_lock = threading.Lock()

    def worker(index):
        rng = random.Random(SEED + index)
        for _ in range(OPERATIONS_PER_THREAD):
            try:
                kind, status = random_operation(rng, client, today, booking_ids, lock)
            except Exception as exc:  # connection failure counts as a failure
                kind, status = "error", f"{type(exc).__name__}"
            with record_lock:
                records.append((kind, status))

    started = time.perf_counter()
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    elapsed = time.perf_counter() - started
    failures = [r for r in records if r[0] == "error" or r[1] not in EXPECTED.get(r[0], set())]
    conflicts = [r for r in records if r[0] == "create_conflict"]
    by_kind = {}
    for kind, status in records:
        by_kind.setdefault(kind, {}).setdefault(str(status), 0)
        by_kind[kind][str(status)] += 1
    server_errors = sum(1 for r in records if isinstance(r[1], int) and r[1] >= 500)
    invalid = [r for r in records if r[0] == "create_invalid"]
    return {
        "threads": THREADS, "operations": len(records), "elapsed_seconds": round(elapsed, 2),
        "throughput_rps": round(len(records) / elapsed, 1),
        "failures": len(failures), "failure_rate": round(len(failures) / len(records), 5),
        "server_errors": server_errors,
        "invalid_inputs": len(invalid),
        "invalid_inputs_rejected": sum(1 for r in invalid if r[1] == 400),
        "conflicts_attempted": sum(1 for r in conflicts if r[1] not in ("skipped", "released")),
        "conflicts_rejected": sum(1 for r in conflicts if r[1] == 409),
        "conflicts_skipped": sum(1 for r in conflicts if r[1] == "skipped"),
        "conflicts_released": sum(1 for r in conflicts if r[1] == "released"),
        "by_operation": by_kind, "failure_examples": [list(map(str, f)) for f in failures[:10]],
    }


def run():
    tmpdir = tempfile.mkdtemp(prefix="padel_workload_")
    db_path = os.path.join(tmpdir, "workload.db")
    now = datetime.now().replace(microsecond=0)
    server = make_server(db_path, "127.0.0.1", 0, quiet=True)
    conn = db.connect(db_path)
    seeded = seed.seed_demo_data(conn, now)
    conn.close()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = Client(server.server_address[1])
    try:
        today = date.today()
        pages = measure_pages(client)
        creation = measure_booking_creation(client, today)
        reliability = reliability_run(client, today, seeded + PAGE_REPEATS)
    finally:
        server.shutdown()
        server.server_close()
    conn = db.connect(db_path)
    audit = analytics.integrity_audit(conn)
    totals = analytics.summary(conn)
    conn.close()
    shutil.rmtree(tmpdir, ignore_errors=True)
    all_page_p95 = max(p["p95_ms"] for p in pages.values())
    result = {
        "method": __doc__, "environment": common.environment(), "seeded_bookings": seeded,
        "pages": pages, "worst_page_p95_ms": all_page_p95, "booking_creation": creation,
        "reliability": reliability, "integrity_after_workload": audit,
        "bookings_after_workload": totals["total"],
    }
    common.write_json("workload.json", result)
    return result


if __name__ == "__main__":
    data = run()
    print("worst page p95", data["worst_page_p95_ms"], "ms; creation", data["booking_creation"])
    print({k: v for k, v in data["reliability"].items() if k != "by_operation"})
    print(data["integrity_after_workload"])
