"""Needs the real Swiss Ephemeris (skipped on machines without it; runs on CI)."""
from datetime import datetime, timezone

import pytest
import swisseph

import ephemeris

real = hasattr(swisseph, "__file__")
pytestmark = pytest.mark.skipif(not real, reason="real pyswisseph not installed")

WHEN = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


def test_sidereal_is_tropical_minus_the_lahiri_ayanamsa():
    sid = ephemeris.get_positions(WHEN, zodiac="sidereal")
    trop = ephemeris.get_positions(WHEN, zodiac="tropical")
    for p in ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Rahu"):
        diff = (trop[p]["longitude"] - sid[p]["longitude"]) % 360
        assert 23.9 < diff < 24.5, (p, diff)          # Lahiri ayanamsa in 2026 is ~24.2 degrees


def test_known_vedic_placements_for_december_2026():
    sid = ephemeris.get_positions(WHEN, zodiac="sidereal")
    trop = ephemeris.get_positions(WHEN, zodiac="tropical")
    assert sid["Saturn"]["sign"] == "Pisces" and trop["Saturn"]["sign"] == "Aries"
    assert sid["Sun"]["sign"] == "Sagittarius"            # sidereal Sun is in Sagittarius from mid-Nov to mid-Jan
    assert sid["Ketu"]["longitude"] == pytest.approx((sid["Rahu"]["longitude"] + 180) % 360, abs=1e-3)


def test_tropical_equinox_anchor():
    # March 2026 equinox ~ 2026-03-20 14:46 UTC: tropical Sun at 0 Aries; sidereal Sun still in Pisces
    eq = datetime(2026, 3, 20, 15, 0, tzinfo=timezone.utc)
    assert ephemeris.get_positions(eq, zodiac="tropical")["Sun"]["longitude"] == pytest.approx(0.0, abs=0.1) or \
        ephemeris.get_positions(eq, zodiac="tropical")["Sun"]["longitude"] > 359.9
    assert ephemeris.get_positions(eq, zodiac="sidereal")["Sun"]["sign"] == "Pisces"
