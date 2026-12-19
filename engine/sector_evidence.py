"""
Per-sector evidence: does Graha's frozen sig-2 reading of a sector actually line up with
what that sector's fund did the following week?

Method (fixed before any result was seen -- see signals.py; nothing here is tuned):
  * Replay every Monday-Friday week since START. The week's reading is the mean daily
    sector score over its trading days (the sky is deterministic, exactly what the live
    forecast shows). |mean| >= DIRECTION_BAR is a call; alignment >= STRONG_BAR a strong call.
  * Outcome = the sector fund's open-of-Monday -> close-of-Friday return. Flat weeks
    (|ret| < 0.3%) are "no call", the same rule used everywhere on the dashboard.
  * DISCOVERY = weeks before HOLDOUT_START, HOLDOUT = weeks from it. The rules were not
    fitted to either, but the split still shows whether an apparent edge persists.
  * Because 15 sectors are tested at once, a lone lucky sector is expected by chance, so
    the bar is strict: the HOLDOUT lower bound at Z_STRICT (a 5%-total error budget across
    15 tests, Bonferroni) must beat a no-skill caller with the same up/down mix, 50%, and
    the better of "always up" / "always down", and the discovery period must not contradict.
  * Sensitivity: the same replay in the tropical zodiac is reported (never used to pick).

Needs the real ephemeris, so it runs on GitHub Actions. Cost: one Twelve Data call per
sector fund (15), 8 s apart. Stored in analog_cache as 'sector_evidence_<RULES_VERSION>'.
"""
import os
from datetime import date, datetime, timedelta, timezone

import evidence_run as ev

START = os.environ.get("EVIDENCE_START", "2010-01-04")
HOLDOUT_START = date(2020, 1, 1)
Z_STRICT = 2.94          # two-sided 5% / 15 sectors
MIN_HOLDOUT_SCORED = 100
STRONG_BAR = 65          # same alignment bar the weekly picks use


def skill_free(bull_share: float, up: float, down: float) -> float:
    return bull_share * up + (1 - bull_share) * down


def weekly_reading(days: list, scores: dict):
    """Mean daily score over the week's trading days, or None if no day has a score."""
    vals = [scores[d] for d in days if d in scores]
    return sum(vals) / len(vals) if vals else None


def alignment(score: float) -> float:
    import signals as sg
    return 100 * min(1.0, abs(score) / sg.ALIGNMENT_FULL_AT)


def evaluate(weeks: list, scores: dict, bars: dict, bar: float = None) -> dict:
    """Pure. weeks: [[date,...]]; scores: {date: daily sector score}; bars: {date: bar}."""
    import signals as sg
    bar = sg.DIRECTION_BAR if bar is None else bar
    buckets = {"discovery": {"all": [], "strong": [], "returns": []},
               "holdout": {"all": [], "strong": [], "returns": []}}
    for days in weeks:
        if len(days) < 4:
            continue
        ret = ev.week_return(bars, days)
        mean = weekly_reading(days, scores)
        if ret is None or mean is None:
            continue
        b = buckets["holdout" if days[0] >= HOLDOUT_START else "discovery"]
        b["returns"].append(ret)
        if abs(mean) < bar:
            continue
        direction = "bullish" if mean > 0 else "bearish"
        rec = {"direction": direction, "ret": ret, "correct": ev.verdict(direction, ret)}
        b["all"].append(rec)
        if alignment(mean) >= STRONG_BAR:
            b["strong"].append(rec)
    out = {}
    for name, b in buckets.items():
        out[name] = {"all": ev.summarize(b["all"]), "strong": ev.summarize(b["strong"]),
                     "baseline": ev.baselines(b["returns"])}
        for tier in ("all", "strong"):   # the strict (multiple-testing) interval for the gate
            s = out[name][tier]
            lo, hi = ev.wilson(s["hits"], s["scored"], Z_STRICT)
            s["ci_strict"] = [lo, hi]
    return out


def gate(result: dict) -> dict:
    """Pure: {validated, reason} from evaluate()'s output, on the 'all calls' tier."""
    d, h = result["discovery"], result["holdout"]
    ha, da = h["all"], d["all"]
    hb = h["baseline"]
    if ha["scored"] < MIN_HOLDOUT_SCORED or "always_up" not in hb:
        return {"validated": False, "reason": f"Only {ha['scored']} scored holdout weeks; at least {MIN_HOLDOUT_SCORED} needed."}
    expected = skill_free(ha["bullish_share"] or 0.0, hb["always_up"], hb["always_down"])
    best = max(hb["always_up"], hb["always_down"])
    low = ha["ci_strict"][0]
    pc = lambda v: f"{v * 100:.1f}%"
    if low <= max(0.5, expected):
        return {"validated": False, "reason": (
            f"Holdout {pc(ha['accuracy'])} right over {ha['scored']} weeks (strict lower bound {pc(low)}); "
            f"chance with the same up/down mix is about {pc(expected)}. No measurable edge.")}
    if ha["accuracy"] <= best:
        return {"validated": False, "reason": f"Holdout {pc(ha['accuracy'])} does not beat always saying the better of up/down ({pc(best)})."}
    if da["scored"] >= 50 and da["accuracy"] is not None and da["accuracy"] <= 0.5:
        return {"validated": False, "reason": f"Holdout looked good ({pc(ha['accuracy'])}) but 2010-2019 was {pc(da['accuracy'])}: not consistent."}
    return {"validated": True, "reason": (
        f"Holdout {pc(ha['accuracy'])} right over {ha['scored']} weeks (strict lower bound {pc(low)}), above chance "
        f"({pc(expected)}) and always-one-way ({pc(best)}); 2010-2019 agreed ({pc(da['accuracy']) if da['accuracy'] is not None else 'n/a'}).")}


def daily_scores(days: list, zodiac: str) -> dict:
    """{sector: {date: score}} for the given trading days (12:00 UTC sky each day)."""
    import signals as sg
    out = {}
    for d in days:
        sky = sg.generate_signals(date=datetime(d.year, d.month, d.day, 12, 0, tzinfo=timezone.utc), zodiac=zodiac)
        for sector, r in sky["sectors"].items():
            out.setdefault(sector, {})[d] = r["score"]
    return out


def run_sector_evidence():
    import supabase_client as db
    import signals as sg
    from rulerships import SECTOR_TICKERS

    end = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    spy = ev._fetch_bars("SPY", START, end)
    weeks = ev.week_groups(list(spy))
    all_days = sorted({d for w in weeks for d in w})
    print(f"sector_evidence: {len(weeks)} weeks, {len(all_days)} trading days from {START}")
    primary = daily_scores(all_days, "sidereal")
    tropical = daily_scores(all_days, "tropical")

    sectors = {}
    for sector, ticker in SECTOR_TICKERS.items():
        try:
            bars = spy if ticker == "SPY" else ev._fetch_bars(ticker, START, end)
        except Exception as e:
            print(f"sector_evidence: {sector} ({ticker}) skipped: {e}")
            sectors[sector] = {"ticker": ticker, "validated": False, "reason": f"No price history available ({e})"[:200]}
            continue
        res = evaluate(weeks, primary[sector], bars)
        verdict = gate(res)
        trop = evaluate(weeks, tropical[sector], bars)
        sectors[sector] = {
            "ticker": ticker, "first_bar": min(bars).isoformat() if bars else None,
            **res, **verdict,
            "tropical_holdout_accuracy": trop["holdout"]["all"]["accuracy"],
            "tropical_discovery_accuracy": trop["discovery"]["all"]["accuracy"],
        }
        h = res["holdout"]["all"]
        print(f"sector_evidence: {sector:24s} {ticker:5s} holdout {h['accuracy']} (n={h['scored']}) "
              f"discovery {res['discovery']['all']['accuracy']} -> {'VALIDATED' if verdict['validated'] else 'not validated'}")

    payload = {
        "rules_version": sg.RULES_VERSION, "zodiac": "sidereal (Lahiri)", "start": START,
        "holdout_start": HOLDOUT_START.isoformat(), "z_strict": Z_STRICT, "weeks": len(weeks),
        "computed_at": datetime.now(timezone.utc).isoformat(), "sectors": sectors,
        "validated_sectors": sorted(s for s, v in sectors.items() if v.get("validated")),
        "notes": ["Rules were fixed before this replay and are not tuned to it.",
                  "A sector counts as validated only if its 2020-now holdout beats chance, the better of always-up/"
                  "always-down, and a strict multiple-testing interval, and 2010-2019 does not contradict it.",
                  "Flat weeks (|return| < 0.3%) are no-calls and excluded.",
                  "Tropical-zodiac results are shown for sensitivity only and never used to choose."],
    }
    print(f"sector_evidence: validated sectors: {payload['validated_sectors'] or 'none'}")
    db.upsert("analog_cache", {"key": f"sector_evidence_{sg.RULES_VERSION}", "payload": payload,
                               "computed_at": payload["computed_at"]}, on_conflict="key")
    return payload


if __name__ == "__main__":
    run_sector_evidence()
