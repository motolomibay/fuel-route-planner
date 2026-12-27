import pytest

from routing.errors import BadLocation, Unroutable
from routing.locations import resolve


@pytest.mark.parametrize(
    "text, label, lat, lon",
    [
        ("Chicago, IL", "Chicago, IL", 41.85, -87.65),
        ("  new york   ny ", "New York, NY", 40.75, -73.98),
        ("St Louis,mo", "St. Louis, MO", 38.63, -90.20),
        ("Chicago, IL, USA", "Chicago, IL", 41.85, -87.65),
        ("new york new york", "New York, NY", 40.75, -73.98),
        ("Charleston, West Virginia", "Charleston, WV", 38.35, -81.63),
        ("60601", "60601", 41.89, -87.62),
        ("42.3314, -83.0458", "42.3314,-83.0458", 42.33, -83.05),  # Detroit riverfront
        ("25.76,-80.19", "25.76,-80.19", 25.76, -80.19),  # Miami waterfront
    ],
)
def test_resolves(text, label, lat, lon):
    place = resolve(text)
    assert place.label == label
    assert (place.lat, place.lon) == pytest.approx((lat, lon), abs=0.03)


@pytest.mark.parametrize("text", ["somewhere", "Gotham, FL", "00000", "95,-200"])
def test_rejects_unreadable(text):
    with pytest.raises(BadLocation):
        resolve(text)


@pytest.mark.parametrize("text", ["Toronto, ON", "43.65,-79.38", "42.3149,-83.0364"])
def test_rejects_outside_usa(text):  # the last one is Windsor, across from Detroit
    with pytest.raises(Unroutable, match="outside the USA"):
        resolve(text)
