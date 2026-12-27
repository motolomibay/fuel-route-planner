import csv
import re
from collections import Counter, defaultdict
from statistics import median

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db import transaction

from routing.geocoding import CityTable, Nominatim, distance, is_ambiguous
from routing.models import FuelStation

CANADA = {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}
FIELDS = ["opis_id", "name", "address", "city", "state", "price"]


def read_prices(path):
    """US stations from the raw price list, one per OPIS ID at its lowest price."""
    best = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k: " ".join(v.split()) for k, v in row.items()}
            if row["State"] in CANADA:
                continue
            station = {
                "opis_id": row["OPIS Truckstop ID"],
                "name": row["Truckstop Name"],
                "address": row["Address"],
                "city": row["City"],
                "state": row["State"],
                "price": row["Retail Price"],
                "rack": row["Rack ID"],
            }
            kept = best.get(station["opis_id"])
            if kept is None or float(station["price"]) < float(kept["price"]):
                best[station["opis_id"]] = station
    return list(best.values())


def highways(station):
    """{(state, highway): exit number or None}, e.g. {("KY", "I24"): 86}."""
    address = station["address"].upper()
    exit_match = re.search(r"EXIT (\d+)", address)
    exit_number = int(exit_match[1]) if exit_match else None
    return {
        (station["state"], kind + number): exit_number if kind == "I" else None
        for kind, number in re.findall(r"\b(I|US|SR)[- ]?(\d+)", address)
    }


def geocode(stations, cities, fallback):
    """Split stations into (located, missed).

    States often have several cities with the same name. To choose, compare
    each one with stations whose city is unique: it should be near the closest
    exits on the same interstate (exit numbers count miles) or, without an
    exit, near stations on the same highway and the same Rack ID (terminal).
    """
    found = {}
    on_highway, on_rack = defaultdict(list), defaultdict(list)
    for s in stations:
        place = (s["city"], s["state"])
        if place not in found:
            found[place] = cities.candidates(*place)
        places, _ = found[place]
        if places and not is_ambiguous(places):
            point = max(places)[1:]
            on_rack[s["rack"]].append(point)
            for road, exit_number in highways(s).items():
                on_highway[road].append((exit_number, point))
    rack_centers = {
        rack: (median(lat for lat, _ in points), median(lon for _, lon in points))
        for rack, points in on_rack.items()
    }

    def mismatch(point, station):
        def nearest(points):
            return min((distance(point, p) for p in points), default=0)

        by_exit, by_road = [], []
        for road, exit_number in highways(station).items():
            by_road += [p for _, p in on_highway[road]]
            if exit_number is not None:
                exits = [n for n in on_highway[road] if n[0] is not None]
                exits.sort(key=lambda n: abs(n[0] - exit_number))
                by_exit += [p for _, p in exits[:3]]
        if by_exit:
            return nearest(by_exit)
        return nearest(by_road) + distance(point, rack_centers.get(station["rack"], point))

    located, missed = [], []
    for s in stations:
        places, method = found[s["city"], s["state"]]
        if places:
            # Most populous first, so population settles ties.
            points = [p[1:] for p in sorted(places, reverse=True)]
            point = min(points, key=lambda p: mismatch(p, s)) if is_ambiguous(places) else points[0]
        else:
            point, method = fallback(s["city"], s["state"]), "nominatim"
        if point:
            located.append({**s, "lat": point[0], "lon": point[1], "method": method})
        else:
            missed.append(s)
    return located, missed


def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def save_stations(path):
    """Replace every FuelStation with the rows of the geocoded file."""
    with open(path, newline="", encoding="utf-8") as f:
        stations = [
            FuelStation(**{k: row[k] for k in FIELDS}, lat=float(row["lat"]), lon=float(row["lon"]))
            for row in csv.DictReader(f)
        ]
    with transaction.atomic():
        FuelStation.objects.all().delete()
        FuelStation.objects.bulk_create(stations, batch_size=1000)
    return len(stations)


class Command(BaseCommand):
    help = "Load fuel stations from data/stations.csv."

    def add_arguments(self, parser):
        parser.add_argument(
            "--geocode",
            action="store_true",
            help="first rebuild data/stations.csv from the raw price list (needs network)",
        )

    def handle(self, *args, geocode, **options):
        if geocode:
            self.rebuild()
        count = save_stations(settings.DATA_DIR / "stations.csv")
        cache.clear()  # planned trips hold the old prices
        self.stdout.write(self.style.SUCCESS(f"Loaded {count} stations"))

    def rebuild(self):
        data = settings.DATA_DIR
        stations = read_prices(data / "fuel-prices-for-be-assessment.csv")
        cities = CityTable.from_geonames(settings.BASE_DIR / ".cache" / "US.zip")
        nominatim = Nominatim(data / "nominatim_cache.json")
        located, missed = geocode(stations, cities, nominatim.find)
        write_csv(data / "stations.csv", located, [*FIELDS, "lat", "lon", "method"])
        write_csv(data / "geocode_misses.csv", missed, FIELDS)
        methods = ", ".join(f"{n} {m}" for m, n in Counter(s["method"] for s in located).items())
        self.stdout.write(
            f"Coverage {len(located) / len(stations):.2%}: "
            f"{len(located)} of {len(stations)} ({methods}), {len(missed)} missed"
        )
