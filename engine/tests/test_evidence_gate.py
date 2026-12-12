import evidence_gate as eg
import signals


def ev(scored, acc, lo, hi, bull, up, down):
    return {"methods": {"pick_of_week_replay": {"scored": scored, "accuracy": acc, "ci95": [lo, hi], "bullish_share": bull}},
            "baselines": {"always_up": up, "always_down": down, "weeks": 35000}}


def test_real_replay_result_is_not_validated():
    # The actual 2010-2026 replay: 47.5% right, 29.6% of calls "up", stocks rose 54.5% of weeks.
    out = eg.assess(ev(560, 0.475, 0.434, 0.5164, 0.296, 0.5455, 0.4545))
    assert out["validated"] is False and "No measurable edge" in out["reason"]
    assert 0.48 < out["expected_no_skill"] < 0.49


def test_real_skill_passes_both_tests():
    out = eg.assess(ev(600, 0.62, 0.58, 0.66, 0.5, 0.545, 0.455))
    assert out["validated"] is True


def test_skilled_for_its_mix_but_worse_than_always_one_way_is_rejected():
    # no-skill level for a 50/50 mix is 0.50; 0.54 (low 0.51) clears it, but always-down scores 0.55.
    out = eg.assess(ev(600, 0.54, 0.51, 0.57, 0.5, 0.45, 0.55))
    assert out["validated"] is False and "always saying" in out["reason"]


def test_missing_or_thin_evidence_is_not_validated():
    assert eg.assess(None)["validated"] is False
    assert eg.assess(ev(50, 0.7, 0.6, 0.8, 0.5, 0.5, 0.5))["validated"] is False


def test_nodes_are_never_a_retrograde_signal():
    pos = {"Rahu": {"sign": "Aquarius", "is_retrograde": True}, "Ketu": {"sign": "Leo", "is_retrograde": True}}
    for node in ("Rahu", "Ketu"):
        tone, strength, reason = signals._planet_base_tone(node, pos)
        assert tone == "neutral" and "retrograde" not in reason
