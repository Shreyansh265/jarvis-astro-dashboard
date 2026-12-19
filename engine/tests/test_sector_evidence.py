import random
from datetime import date, timedelta

import evidence_run as ev
import sector_evidence as se


def weeks_between(start: date, end: date):
    out, d = [], start - timedelta(days=start.weekday())
    while d < end:
        out.append([d + timedelta(days=i) for i in range(5)])
        d += timedelta(days=7)
    return out


def synth(weeks, skill, seed=1, drift=0.0):
    """scores/bars where the reading predicts the week's direction with probability `skill`."""
    rng = random.Random(seed)
    scores, bars = {}, {}
    for days in weeks:
        up = rng.random() < 0.5 + drift
        mag = rng.uniform(0.6, 3.0)
        ret = mag if up else -mag
        reading_up = up if rng.random() < skill else not up
        for d in days:
            scores[d] = 0.5 if reading_up else -0.5
        bars[days[0]] = {"open": 100.0, "close": 100.0}
        bars[days[-1]] = {"open": 100.0, "close": 100.0 * (1 + ret / 100)}
    return scores, bars


WEEKS = weeks_between(date(2010, 1, 4), date(2026, 1, 1))


def test_random_reading_is_not_validated():
    scores, bars = synth(WEEKS, skill=0.5)
    out = se.gate(se.evaluate(WEEKS, scores, bars))
    assert out["validated"] is False


def test_genuinely_predictive_reading_is_validated():
    scores, bars = synth(WEEKS, skill=0.75)
    res = se.evaluate(WEEKS, scores, bars)
    out = se.gate(res)
    assert out["validated"] is True, out
    assert res["holdout"]["all"]["accuracy"] > 0.7


def test_modest_luck_does_not_clear_the_strict_bar():
    # 55% on ~300 holdout weeks is within what luck produces across 15 sectors
    scores, bars = synth(WEEKS, skill=0.55, seed=7)
    assert se.gate(se.evaluate(WEEKS, scores, bars))["validated"] is False


def test_edge_that_only_exists_in_holdout_is_rejected():
    s_lo, b_lo = synth(WEEKS, skill=0.30, seed=3)        # anti-predictive before 2020
    s_hi, b_hi = synth(WEEKS, skill=0.80, seed=4)        # strongly predictive after
    scores = {d: (s_hi[d] if d >= se.HOLDOUT_START else s_lo[d]) for d in s_lo}
    bars = {d: (b_hi[d] if d >= se.HOLDOUT_START else b_lo[d]) for d in b_lo}
    out = se.gate(se.evaluate(WEEKS, scores, bars))
    assert out["validated"] is False and "not consistent" in out["reason"]


def test_always_up_market_beats_a_bullish_lean_that_adds_nothing():
    # reading is always bullish and the market goes up 70% of weeks: 70% "accuracy" is just the drift
    rng = random.Random(5)
    scores, bars = {}, {}
    for days in WEEKS:
        up = rng.random() < 0.70
        for d in days:
            scores[d] = 0.5
        bars[days[0]] = {"open": 100.0, "close": 100.0}
        bars[days[-1]] = {"open": 100.0, "close": 101.5 if up else 98.5}
    assert se.gate(se.evaluate(WEEKS, scores, bars))["validated"] is False


def test_thin_history_is_not_validated():
    short = weeks_between(date(2024, 1, 1), date(2025, 1, 1))
    scores, bars = synth(short, skill=0.9)
    out = se.gate(se.evaluate(short, scores, bars))
    assert out["validated"] is False and "holdout weeks" in out["reason"]


def test_weeks_missing_bars_are_skipped_not_scored():
    scores, bars = synth(WEEKS, skill=0.9)
    before = se.evaluate(WEEKS, scores, bars)["discovery"]["all"]["scored"]
    for days in WEEKS[:50]:
        bars.pop(days[-1])
    after = se.evaluate(WEEKS, scores, bars)["discovery"]["all"]["scored"]
    assert before - after >= 45        # 50 weeks lost their Friday bar (a few were flat anyway)
