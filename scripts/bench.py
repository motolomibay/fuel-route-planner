"""Time real trips stage by stage: python scripts/bench.py [rounds]

cold    first request of a new process, nothing cached
warm    running process, trip not cached, so OSRM is called
cached  the same trip again

Calls the public OSRM server, so uncached requests are spaced out by a second.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TRIPS = [
    ("Chicago, IL", "St. Louis, MO"),
    ("Chicago, IL", "Miami, FL"),
    ("New York, NY", "Los Angeles, CA"),
    ("Seattle, WA", "Miami, FL"),
    ("Denver, CO", "Dallas, TX"),
]
CACHE_DIR = tempfile.TemporaryDirectory()  # deleted on exit
STAGES = ["geocode", "osrm", "corridor", "planner", "serialise", "total"]


def start_app():
    """Load the project as the web server does, with a cache of its own."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    sys.path.insert(0, str(ROOT))
    began = time.perf_counter()
    from django.conf import settings

    settings.CACHES["default"]["LOCATION"] = CACHE_DIR.name
    import config.wsgi  # noqa: F401

    return (time.perf_counter() - began) * 1000


def ask(trip):
    from django.test import Client

    client = Client(headers={"host": "localhost", "accept-encoding": "gzip"})
    began = time.perf_counter()
    response = client.get("/api/route/", {"start": trip[0], "finish": trip[1]})
    total = (time.perf_counter() - began) * 1000
    assert response.status_code == 200, response.content
    timing = response.data["meta"]["timing_ms"]
    # Rendering happens after the view has reported its own total.
    timing["serialise"] = total - timing["total"]
    timing["total"] = total
    return timing, len(response.content) / 1024


def cold(trip):
    result = subprocess.run(
        [sys.executable, __file__, "--cold", *trip], capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


def report(name, timings):
    values = defaultdict(list)
    for timing in timings:
        for stage, ms in timing.items():
            values[stage].append(ms)
    for q in (50, 95):
        cells = [f"{np.percentile(values[s], q):.1f}" if s in values else "-" for s in STAGES]
        print(f"| {name} p{q} | " + " | ".join(cells) + " |")


def main(rounds):
    from django.core.cache import caches

    results, boots, sizes = defaultdict(list), [], []
    for trip in TRIPS:
        timing, boot = cold(trip)
        results["cold"].append(timing)
        boots.append(boot)
        time.sleep(1)
    start_app()
    ask(TRIPS[0])
    for _ in range(rounds):
        for trip in TRIPS:
            for cache in caches.all():
                cache.clear()
            time.sleep(1)
            timing, size = ask(trip)
            results["warm"].append(timing)
            sizes.append(size)
            results["cached"] += [ask(trip)[0] for _ in range(5)]
    print("| ms | " + " | ".join(STAGES) + " |\n|" + " --- |" * (len(STAGES) + 1))
    for name in ("cold", "warm", "cached"):
        report(name, results[name])
    print(f"\nServer start {np.median(boots):.0f} ms. Response {np.mean(sizes):.0f} KB on average.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--cold"]:
        boot = start_app()
        print(json.dumps([ask(tuple(sys.argv[2:]))[0], boot]))
    else:
        main(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
