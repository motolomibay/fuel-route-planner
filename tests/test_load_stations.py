from pathlib import Path

import pytest

from routing.geocoding import CityTable
from routing.management.commands import load_stations as loader
from routing.models import FuelStation

CITIES = CityTable(
    [
        ("Cadiz", "KY", 2500, 36.86, -87.83),
        ("Oak Grove", "KY", 7989, 37.34, -86.75),  # bigger, but nowhere near I-24
        ("Oak Grove", "KY", 7444, 36.66, -87.44),
        ("St. Albans", "VT", 6900, 44.81, -73.08),
    ]
)


@pytest.mark.django_db
def test_price_list_to_database(tmp_path):
    stations = loader.read_prices(Path(__file__).parent / "fixtures" / "prices.csv")
    located, missed = loader.geocode(stations, CITIES, fallback=lambda city, state: None)
    assert [s["city"] for s in missed] == ["Atlantis"]

    loader.write_csv(tmp_path / "stations.csv", located, [*loader.FIELDS, "lat", "lon", "method"])
    loader.save_stations(tmp_path / "stations.csv")
    loader.save_stations(tmp_path / "stations.csv")  # reloading must not duplicate

    saved = {s.opis_id: s for s in FuelStation.objects.all()}
    assert saved.keys() == {1, 2, 3}  # no Canadian or unlocated stations
    assert float(saved[1].price) == 3.25  # lowest of the duplicates
    assert (saved[2].lat, saved[2].lon) == (36.66, -87.44)  # chosen by exit number
    assert (saved[3].lat, saved[3].lon) == (44.81, -73.08)  # Saint = St.
