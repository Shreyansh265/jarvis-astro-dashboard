"""
Evidence gate: Graha only presents a pick as RELIABLE when its own long-history replay
(evidence_run.py) shows real skill. "Sure" can't come from the astrological strength
number -- live data shows that number is flat (80-90 strength was right 47% of the time)
-- so the only honest standard is a measured one, fixed here in advance:

  skill        : the replay's lower 95% bound must beat what a no-skill caller with the
                 same up/down mix would score (mix x always-up + mix x always-down), and 50%
  not-worse    : the pick's accuracy must also beat simply always saying "up" / "down"
                 (whichever is better), because that is the free alternative
  sample size  : at least MIN_SCORED scored weeks in the replay

If the evidence is missing, thin or fails either test, the pick is still frozen and scored
(so evidence keeps accumulating) but it is labelled NOT VALIDATED and shown as a study
pick, never as a recommendation.
"""
MIN_SCORED = 200


def skill_free_expectation(bullish_share: float, always_up: float, always_down: float) -> float:
    """Hit rate of a caller with no skill who makes the same share of up/down calls."""
    return bullish_share * always_up + (1 - bullish_share) * always_down


def assess(evidence) -> dict:
    """evidence: the analog_cache payload from evidence_run, or None. Returns
    {validated, reason, accuracy, ci_low, expected_no_skill, best_baseline, scored}."""
    if not evidence or "methods" not in evidence:
        return {"validated": False, "reason": "The 10-year replay of Graha's rules hasn't been run, so nothing backs this call."}
    pick = (evidence.get("methods") or {}).get("pick_of_week_replay") or {}
    base = evidence.get("baselines") or {}
    scored = pick.get("scored") or 0
    if scored < MIN_SCORED or not pick.get("ci95") or pick["ci95"][0] is None or "always_up" not in base:
        return {"validated": False, "scored": scored,
                "reason": f"Only {scored} scored weeks in the replay; at least {MIN_SCORED} are needed."}
    acc, low = pick["accuracy"], pick["ci95"][0]
    expected = skill_free_expectation(pick.get("bullish_share") or 0.0, base["always_up"], base["always_down"])
    best = max(base["always_up"], base["always_down"])
    out = {"scored": scored, "accuracy": acc, "ci_low": low,
           "expected_no_skill": round(expected, 4), "best_baseline": best}
    if low <= max(0.5, expected):
        out.update(validated=False, reason=(
            f"In the replay the pick was right {acc * 100:.1f}% (95% range from {low * 100:.1f}%); "
            f"a caller with no skill and the same up/down mix would score about {expected * 100:.1f}%. No measurable edge."))
    elif acc <= best:
        out.update(validated=False, reason=(
            f"The pick was right {acc * 100:.1f}%, but always saying the better of up/down scores {best * 100:.1f}%."))
    else:
        out.update(validated=True, reason=(
            f"In the replay the pick was right {acc * 100:.1f}% (95% range from {low * 100:.1f}%), "
            f"above the {expected * 100:.1f}% no-skill level and the {best * 100:.1f}% always-one-way level."))
    return out


def load_assessment(db) -> dict:
    """Reads the stored replay and assesses it. Any read failure counts as 'no evidence'."""
    import company_chart as cc
    try:
        rows = db.select("analog_cache", {"key": f"eq.evidence_{cc.RULES_VERSION}", "limit": "1"})
        return assess(rows[0]["payload"] if rows else None)
    except Exception as e:
        print(f"evidence_gate: could not read replay evidence: {e}")
        return assess(None)
