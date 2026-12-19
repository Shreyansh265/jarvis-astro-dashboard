"""
Classical planetary dignity -- the single source of truth for "how strong is this
planet today", used by the signal scorer, the plain-English reasons and the replay.

Everything here is a fixed, published convention (Brihat Parashara Hora Shastra's
natural friendships, the standard exaltation / debilitation signs, standard combustion
orbs). Nothing is fitted to market data.

  dignity(planet, sign) -> exalted | own | friend | neutral | enemy | debilitated
  planet_state(planet, pos) -> dignity + combustion + retrograde + a -1..+1 score

The lunar nodes have no agreed own-sign or friendships, so they only ever score through
exaltation / debilitation (Rahu: Taurus / Scorpio, Ketu the reverse -- the Parashari
convention; other schools differ, which is why the node weights stay low).
"""
from rulerships import SIGN_RULER, EXALTATION, DEBILITATION

NODES = ("Rahu", "Ketu")

# Natural (permanent) friendships. Anything not listed is neutral.
FRIENDS = {
    "Sun": {"Moon", "Mars", "Jupiter"},
    "Moon": {"Sun", "Mercury"},
    "Mars": {"Sun", "Moon", "Jupiter"},
    "Mercury": {"Sun", "Venus"},
    "Jupiter": {"Sun", "Moon", "Mars"},
    "Venus": {"Mercury", "Saturn"},
    "Saturn": {"Mercury", "Venus"},
}
ENEMIES = {
    "Sun": {"Venus", "Saturn"},
    "Moon": set(),
    "Mars": {"Mercury"},
    "Mercury": {"Moon"},
    "Jupiter": {"Mercury", "Venus"},
    "Venus": {"Sun", "Moon"},
    "Saturn": {"Sun", "Moon", "Mars"},
}

# Degrees from the Sun inside which a planet is "combust" (burnt, weakened).
COMBUST_ORB = {"Moon": 12.0, "Mars": 17.0, "Mercury": 14.0, "Jupiter": 11.0, "Venus": 10.0, "Saturn": 15.0}
COMBUST_ORB_RETRO = {"Mercury": 12.0, "Venus": 8.0}

DIGNITY_SCORE = {"exalted": 1.0, "own": 0.7, "friend": 0.35, "neutral": 0.0, "enemy": -0.35, "debilitated": -1.0}
COMBUST_PENALTY = -0.4

NODE_EXALTATION = {"Rahu": "Taurus", "Ketu": "Scorpio"}
NODE_DEBILITATION = {"Rahu": "Scorpio", "Ketu": "Taurus"}


def dignity(planet: str, sign: str) -> str:
    if planet in NODES:
        if sign == NODE_EXALTATION[planet]:
            return "exalted"
        if sign == NODE_DEBILITATION[planet]:
            return "debilitated"
        return "neutral"
    if EXALTATION.get(planet) == sign:
        return "exalted"
    if DEBILITATION.get(planet) == sign:
        return "debilitated"
    lord = SIGN_RULER[sign]
    if lord == planet:
        return "own"
    if lord in FRIENDS.get(planet, ()):
        return "friend"
    if lord in ENEMIES.get(planet, ()):
        return "enemy"
    return "neutral"


def angular_separation(lon_a: float, lon_b: float) -> float:
    d = abs(lon_a - lon_b) % 360
    return min(d, 360 - d)


def is_combust(planet: str, pos: dict) -> bool:
    if planet == "Sun" or planet in NODES or "Sun" not in pos:
        return False
    retro = pos[planet]["is_retrograde"]
    orb = (COMBUST_ORB_RETRO.get(planet) if retro else None) or COMBUST_ORB.get(planet)
    if orb is None:
        return False
    return angular_separation(pos[planet]["longitude"], pos["Sun"]["longitude"]) <= orb


def planet_state(planet: str, pos: dict) -> dict:
    sign = pos[planet]["sign"]
    d = dignity(planet, sign)
    combust = is_combust(planet, pos)
    retro = bool(pos[planet]["is_retrograde"]) and planet not in NODES and planet not in ("Sun", "Moon")
    score = DIGNITY_SCORE[d] + (COMBUST_PENALTY if combust else 0.0)
    return {"planet": planet, "sign": sign, "dignity": d, "combust": combust, "retrograde": retro,
            "score": max(-1.0, min(1.0, score))}


def condition(planet: str, pos: dict) -> str:
    """One word for the planet's most notable state today (precedence: a real dignity,
    then combustion, then retrograde, else neutral)."""
    st = planet_state(planet, pos)
    if st["dignity"] != "neutral":
        return st["dignity"]
    if st["combust"]:
        return "combust"
    if st["retrograde"]:
        return "retrograde"
    return "neutral"
