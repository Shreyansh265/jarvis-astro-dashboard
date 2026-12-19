"""
Converts a day's planetary positions into a reading for EVERY sector.

RULES_VERSION "sig-2" (Dec 2026), pre-registered -- these numbers were fixed before any
sector replay was run and must not be edited to chase a result (a new version gets a new
name and its own replay):

  * Each sector has 2+ ruling planets (rulerships.PLANET_SECTOR_RULES).
  * Each ruler is scored -1..+1 from its classical DIGNITY in the sign it is in today
    (exalted +1, own sign +.7, friend's sign +.35, neutral 0, enemy's sign -.35,
    debilitated -1), minus .4 if it is combust (too close to the Sun).
  * Sector score = weighted average of its rulers' scores (weights = the static priors),
    plus up to +-.2 from tight aspects between the rulers and other planets
    (trine/sextile-style "bullish" aspects add, square/opposition subtract).
  * direction: bullish if score >= +DIRECTION_BAR, bearish if <= -DIRECTION_BAR, else
    neutral ("balanced"). A retrograde ruler does not change the direction; it marks the
    day "choppy" and trims the alignment by 10%.
  * possibility_indicator (shown as "signal alignment", never as a probability) =
    100 * min(1, |score| / ALIGNMENT_FULL_AT), x .9 if choppy.

Learned rule weights from the old rule set (sig-1) are deliberately NOT applied: they
were adjusted to outcomes of a different rule set, and the replay found no measurable
edge to learn from. The weights table is untouched, so learning can be switched back on
once a replay shows a rule is worth learning.
"""
from datetime import datetime, timezone

from rulerships import PLANET_SECTOR_RULES, SECTOR_TICKERS
from ephemeris import get_positions, get_aspects
import dignity as dg

RULES_VERSION = "sig-2"
DIRECTION_BAR = 0.15
ALIGNMENT_FULL_AT = 0.8
ASPECT_BUMP = 0.08
ASPECT_CAP = 0.2
MOON_ASPECT_FACTOR = 0.5
LEARNED_WEIGHTS_ENABLED = False

_DIGNITY_WORDS = {
    "exalted": "is exalted in {sign} (its strongest placement)",
    "own": "is in its own sign {sign} (strong and comfortable)",
    "friend": "is in {sign}, a friendly sign (supported)",
    "neutral": "is in {sign}, a neutral sign",
    "enemy": "is in {sign}, an unfriendly sign (strained)",
    "debilitated": "is debilitated in {sign} (its weakest placement)",
}


def sector_rulers() -> dict:
    """{sector: [planet, ...]} -- the inverse of PLANET_SECTOR_RULES, in a stable order."""
    out = {s: [] for s in SECTOR_TICKERS}
    for planet, rule in PLANET_SECTOR_RULES.items():
        for sector in rule["sectors"]:
            if sector in out:
                out[sector].append(planet)
    return out


def planet_reason(planet: str, state: dict) -> str:
    text = f"{planet} " + _DIGNITY_WORDS[state["dignity"]].format(sign=state["sign"])
    if state["combust"]:
        text += "; too close to the Sun (combust), which weakens it"
    if state["retrograde"]:
        text += "; moving backwards (retrograde), so expect choppy trading"
    return text


def _planet_base_tone(planet: str, pos: dict) -> tuple:
    """(tone, strength, reason) for ONE planet. Kept for backtest.py / horizon_picks.py, which
    score single-planet rules: tone is bullish/bearish when the planet's dignity score is
    non-zero, else 'volatile' for a retrograde planet, else 'neutral'."""
    st = dg.planet_state(planet, pos)
    reason = planet_reason(planet, st)
    if st["score"] > 0:
        return ("bullish", round(0.3 + 0.6 * st["score"], 3), reason)
    if st["score"] < 0:
        return ("bearish", round(0.3 + 0.6 * -st["score"], 3), reason)
    if st["retrograde"]:
        return ("volatile", 0.6, reason)
    return ("neutral", 0.3, reason)


def score_sectors(pos: dict, aspects: list, rule_weights: dict = None) -> dict:
    """Pure: sky -> {sector: reading}. Every sector in SECTOR_TICKERS gets a reading."""
    weights_override = rule_weights if LEARNED_WEIGHTS_ENABLED else None
    states = {p: dg.planet_state(p, pos) for p in PLANET_SECTOR_RULES if p in pos}
    results = {}

    for sector, rulers in sector_rulers().items():
        rulers = [p for p in rulers if p in states]
        if not rulers:
            continue
        # Most influential ruler first (stable for ties), so the headline reason and the
        # long-term note always lead with the planet doing the most work. Score is unaffected.
        rulers.sort(key=lambda p: -abs(states[p]["score"]) * PLANET_SECTOR_RULES[p]["weight"])
        num = den = 0.0
        reasons, choppy = [], False
        for planet in rulers:
            w = (weights_override or {}).get(planet, PLANET_SECTOR_RULES[planet]["weight"])
            st = states[planet]
            num += w * st["score"]
            den += w
            choppy = choppy or st["retrograde"]
            reasons.append(planet_reason(planet, st))

        aspect_adj, seen = 0.0, set()
        for asp in aspects:
            if asp["tone"] not in ("bullish", "bearish"):
                continue
            if not any(p in rulers for p in (asp["planet1"], asp["planet2"])):
                continue
            key = (asp["planet1"], asp["planet2"], asp["aspect"])
            if key in seen:
                continue
            seen.add(key)
            bump = ASPECT_BUMP * (MOON_ASPECT_FACTOR if "Moon" in (asp["planet1"], asp["planet2"]) else 1.0)
            if asp["tone"] == "bullish":
                aspect_adj += bump
                reasons.append(f"{asp['planet1']}-{asp['planet2']} {asp['aspect']} supports this sector")
            else:
                aspect_adj -= bump
                reasons.append(f"{asp['planet1']}-{asp['planet2']} {asp['aspect']} pressures this sector")
        aspect_adj = max(-ASPECT_CAP, min(ASPECT_CAP, aspect_adj))

        score = max(-1.0, min(1.0, (num / den if den else 0.0) + aspect_adj))
        if score >= DIRECTION_BAR:
            direction = "bullish"
        elif score <= -DIRECTION_BAR:
            direction = "bearish"
        else:
            direction = "neutral"
        alignment = 100 * min(1.0, abs(score) / ALIGNMENT_FULL_AT)
        if choppy:
            alignment *= 0.9
        results[sector] = {
            "direction": direction,
            "possibility_indicator": round(alignment),
            "score": round(score, 3),
            "bullish_score": round(max(score, 0.0), 3),
            "bearish_score": round(max(-score, 0.0), 3),
            "reasons": list(dict.fromkeys(reasons)),
            "contributing_planets": rulers,
            "choppy": choppy,
            "rules_version": RULES_VERSION,
        }
    return results


def generate_signals(date=None, rule_weights: dict = None, zodiac: str = None) -> dict:
    """Returns {"date", "positions", "aspects", "sectors": {sector: reading}}."""
    date = date or datetime.now(timezone.utc)
    pos = get_positions(date, zodiac=zodiac)
    aspects = get_aspects(pos)
    return {"date": date.isoformat(), "positions": pos, "aspects": aspects,
            "sectors": score_sectors(pos, aspects, rule_weights)}


if __name__ == "__main__":
    import json
    out = generate_signals()
    print(json.dumps({k: {x: v[x] for x in ("direction", "possibility_indicator", "score")}
                      for k, v in out["sectors"].items()}, indent=2))
