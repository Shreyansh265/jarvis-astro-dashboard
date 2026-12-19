"""sig-2: every sector is read every day, from classical dignity, with no standing artifacts."""
import dignity as dg
import signals as sg
from rulerships import SECTOR_TICKERS, PLANET_SECTOR_RULES, SIGNS


def sky(**signs):
    """A synthetic sky: every planet in Gemini (a sign that is neutral/friendly for few) unless
    overridden, 90+ degrees from the Sun so nothing is combust. Longitudes are only used for
    combustion, so keep planets far from the Sun unless a test says otherwise."""
    pos = {}
    for i, p in enumerate(["Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Rahu", "Ketu"]):
        sign = signs.get(p, "Gemini")
        lon = SIGNS.index(sign) * 30 + 15 + (i * 0.0)
        pos[p] = {"longitude": lon, "sign": sign, "degree_in_sign": 15.0, "is_retrograde": False, "speed": 1.0}
    # push everyone away from the Sun's longitude unless the test placed them deliberately
    for p in pos:
        if p != "Sun" and p not in signs and abs(pos[p]["longitude"] - pos["Sun"]["longitude"]) < 20:
            pos[p]["longitude"] = (pos["Sun"]["longitude"] + 120) % 360
    return pos


def test_every_sector_has_two_or_more_rulers_and_a_reading():
    rulers = sg.sector_rulers()
    assert set(rulers) == set(SECTOR_TICKERS)
    assert all(len(v) >= 2 for v in rulers.values())
    out = sg.score_sectors(sky(), [])
    assert set(out) == set(SECTOR_TICKERS)          # none is ever "unread"


def test_dignity_table_known_cases():
    assert dg.dignity("Saturn", "Aries") == "debilitated"
    assert dg.dignity("Saturn", "Libra") == "exalted"
    assert dg.dignity("Saturn", "Capricorn") == "own"
    assert dg.dignity("Saturn", "Gemini") == "friend"        # Mercury's sign
    assert dg.dignity("Saturn", "Leo") == "enemy"            # Sun's sign
    assert dg.dignity("Saturn", "Sagittarius") == "neutral"  # Jupiter's sign
    assert dg.dignity("Rahu", "Taurus") == "exalted" and dg.dignity("Ketu", "Taurus") == "debilitated"
    assert dg.dignity("Rahu", "Leo") == "neutral"            # nodes have no own/friend signs


def test_strong_rulers_lean_bullish_weak_lean_bearish():
    up = sg.score_sectors(sky(Mars="Capricorn", Saturn="Libra"), [])      # both Industrials rulers exalted
    down = sg.score_sectors(sky(Mars="Cancer", Saturn="Aries"), [])       # both debilitated
    assert up["Industrials"]["direction"] == "bullish" and up["Industrials"]["possibility_indicator"] == 100
    assert down["Industrials"]["direction"] == "bearish" and down["Industrials"]["possibility_indicator"] == 100


def test_sectors_with_different_rulers_get_different_readings():
    out = sg.score_sectors(sky(Jupiter="Cancer", Saturn="Aries"), [])     # Jupiter exalted, Saturn debilitated
    assert out["Healthcare"]["score"] != out["Industrials"]["score"]
    assert out["Healthcare"]["reasons"] != out["Industrials"]["reasons"]


def test_balanced_sky_is_neutral_not_a_forced_call():
    out = sg.score_sectors(sky(), [])
    assert all(r["direction"] in ("neutral", "bullish", "bearish") for r in out.values())
    assert out["Energy"]["possibility_indicator"] < 65      # nothing strong, so not pick-grade


def test_combustion_weakens_a_planet():
    pos = sky(Mercury="Virgo")                  # Mercury exalted...
    pos["Sun"]["longitude"], pos["Mercury"]["longitude"] = 165.0, 170.0   # ...but 5 degrees from the Sun
    assert dg.is_combust("Mercury", pos)
    st = dg.planet_state("Mercury", pos)
    assert st["dignity"] == "exalted" and st["score"] == 0.6    # 1.0 - 0.4
    pos["Mercury"]["longitude"] = 100.0
    assert not dg.is_combust("Mercury", pos)


def test_retrograde_marks_choppy_and_trims_alignment_but_not_direction():
    calm, rough = sky(Mars="Capricorn", Saturn="Libra"), sky(Mars="Capricorn", Saturn="Libra")
    rough["Mars"]["is_retrograde"] = True
    a, b = sg.score_sectors(calm, [])["Industrials"], sg.score_sectors(rough, [])["Industrials"]
    assert a["direction"] == b["direction"] == "bullish" and b["choppy"] and not a["choppy"]
    assert b["possibility_indicator"] == 90 and a["possibility_indicator"] == 100


def test_aspects_nudge_but_are_capped():
    base = sg.score_sectors(sky(), [])["Technology"]["score"]
    trines = [{"planet1": "Mercury", "planet2": p, "aspect": "Trine", "tone": "bullish", "exact_diff": 120.0}
              for p in ("Sun", "Venus", "Mars", "Jupiter", "Saturn")]
    boosted = sg.score_sectors(sky(), trines)["Technology"]["score"]
    assert 0 < boosted - base <= sg.ASPECT_CAP + 1e-9


def test_node_pair_is_not_a_permanent_aspect():
    import ephemeris
    pos = sky()
    pos["Rahu"]["longitude"], pos["Ketu"]["longitude"] = 100.0, 280.0
    pairs = {frozenset((a["planet1"], a["planet2"])) for a in ephemeris.get_aspects(pos)}
    assert frozenset(("Rahu", "Ketu")) not in pairs


def test_learned_weights_are_ignored_under_sig2():
    s1 = sg.score_sectors(sky(Jupiter="Cancer"), [])["Healthcare"]["score"]
    s2 = sg.score_sectors(sky(Jupiter="Cancer"), [], rule_weights={"Jupiter": 0.01, "Ketu": 0.99})["Healthcare"]["score"]
    assert s1 == s2


def test_single_planet_tone_helper_for_backtests():
    pos = sky(Saturn="Aries", Jupiter="Cancer", Mars="Gemini")
    assert sg._planet_base_tone("Saturn", pos)[0] == "bearish"
    assert sg._planet_base_tone("Jupiter", pos)[0] == "bullish"
    assert sg._planet_base_tone("Mars", pos)[0] in ("neutral", "bullish", "bearish")


def test_every_planet_rule_targets_a_real_sector():
    for planet, rule in PLANET_SECTOR_RULES.items():
        assert all(s in SECTOR_TICKERS for s in rule["sectors"]), planet


def test_headline_reason_leads_with_the_most_influential_ruler():
    # Healthcare rulers are Jupiter and Ketu; Jupiter exalted dominates, Ketu is neutral
    out = sg.score_sectors(sky(Jupiter="Cancer"), [])["Healthcare"]
    assert out["contributing_planets"][0] == "Jupiter"
    assert out["reasons"][0].startswith("Jupiter is exalted")
