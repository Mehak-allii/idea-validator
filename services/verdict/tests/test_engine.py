"""Unit tests for every gate, threshold edge, sensitivity check and what-if (M11 'Must have')."""
import pytest
from src.engine import (
    apply_objections,
    apply_whatif,
    decide,
    shift_weight,
    weighted_score,
)
from src.models import DIMENSIONS, DimensionScore, EngineConfig, GateInput, Profile, VerdictRequest

CFG = EngineConfig()


def make_req(scores=None, confs=None, goal="portfolio", gates=None, profile=None):
    scores = scores or {"demand_pain": 3.5, "competition": 2.0, "differentiation": 3.0,
                        "feasibility": 4.0, "risk": 3.5, "learning": 4.5}
    confs = confs or {d: 0.8 for d in DIMENSIONS}
    return VerdictRequest(
        idea_id="idea_1",
        profile=profile or Profile(goal=goal, hours_per_week=10, weeks_available=12, team_size=2),
        gates=gates or GateInput(n_sources=5, n_platforms=2, est_effort_hours=100),
        scores=[DimensionScore(dimension=d, score=scores[d], confidence=confs[d],
                               evidence_ids=[f"card_{d}#c0"]) for d in DIMENSIONS],
    )


# ---------- worked example (Description 5.4)
def test_worked_example_score_is_70_5_and_go():
    v = decide(make_req(), CFG)
    assert v.score == 70.5
    assert v.verdict == "GO"


def test_worked_example_is_borderline_on_feasibility_weight_drop():
    v = decide(make_req(), CFG)
    assert v.stability == "BORDERLINE"
    assert any("feasibility x0.80" in f["change"] for f in v.sensitivity["flips"])
    assert v.sensitivity["runs"] == 14


def test_shift_weight_matches_worked_example():
    w = CFG.weight_presets["portfolio"]
    w2 = shift_weight(w, "feasibility", 0.8)
    assert abs(sum(w2.values()) - 100) < 1e-9
    s = weighted_score({"demand_pain": 3.5, "competition": 2.0, "differentiation": 3.0,
                        "feasibility": 4.0, "risk": 3.5, "learning": 4.5}, w2)
    assert round(s, 1) == 69.9


def test_what_would_make_go_competition_to_3_gives_73_5():
    v = decide(make_req(), CFG)
    comp = [c for c in v.what_would_make_go if c.dimension == "competition"]
    assert v.what_would_make_go, "should suggest at least one change"
    # smallest stable change is listed first; competition +1 is a valid stable GO
    v2 = apply_whatif(make_req(), "competition", 3.0, CFG)
    assert v2.score == 73.5 and v2.verdict == "GO" and v2.stability == "STABLE"
    assert v2.version == 2
    assert all(c.new_verdict == "GO" for c in v.what_would_make_go)
    assert comp == [] or comp[0].to_score <= 3.0


# ---------- gates
def test_evidence_gate_too_few_sources():
    v = decide(make_req(gates=GateInput(n_sources=2, n_platforms=2, est_effort_hours=10)), CFG)
    assert v.verdict == "INSUFFICIENT_EVIDENCE" and v.gates["evidence"] == "fail"
    assert "source" in v.reason


def test_evidence_gate_one_platform():
    v = decide(make_req(gates=GateInput(n_sources=5, n_platforms=1, est_effort_hours=10)), CFG)
    assert v.verdict == "INSUFFICIENT_EVIDENCE" and "platform" in v.reason


def test_feasibility_gate_states_hours_gap():
    p = Profile(goal="portfolio", hours_per_week=5, weeks_available=4, team_size=1)  # 20 h
    v = decide(make_req(profile=p, gates=GateInput(n_sources=5, n_platforms=2, est_effort_hours=200)), CFG)
    assert v.verdict == "NO-GO" and v.gates["feasibility"] == "fail"
    assert "gap 180" in v.reason


def test_same_idea_differs_by_team_hours():
    gates = GateInput(n_sources=5, n_platforms=2, est_effort_hours=150)
    big = Profile(goal="portfolio", hours_per_week=10, weeks_available=10, team_size=2)  # 200 h
    solo = Profile(goal="portfolio", hours_per_week=5, weeks_available=4, team_size=1)   # 20 h
    assert decide(make_req(profile=big, gates=gates), CFG).verdict == "GO"
    assert decide(make_req(profile=solo, gates=gates), CFG).verdict == "NO-GO"


def test_risk_gate_names_blocker():
    v = decide(make_req(gates=GateInput(n_sources=5, n_platforms=2, est_effort_hours=10,
                                        risk_blocker="Stores medical records")), CFG)
    assert v.verdict == "NO-GO" and "medical" in v.reason


def test_duplicate_gate_fails_when_differentiation_low():
    s = {"demand_pain": 4, "competition": 4, "differentiation": 2.5, "feasibility": 4, "risk": 4, "learning": 4}
    v = decide(make_req(scores=s, gates=GateInput(n_sources=5, n_platforms=2, est_effort_hours=10,
                                                  duplicate_product="Notion")), CFG)
    assert v.verdict == "NO-GO" and "Notion" in v.reason


def test_duplicate_gate_passes_when_differentiation_3_or_more():
    s = {"demand_pain": 4, "competition": 4, "differentiation": 3.0, "feasibility": 4, "risk": 4, "learning": 4}
    v = decide(make_req(scores=s, gates=GateInput(n_sources=5, n_platforms=2, est_effort_hours=10,
                                                  duplicate_product="Notion")), CFG)
    assert v.gates["duplicate"] == "pass"


def test_gate_order_evidence_before_feasibility():
    p = Profile(hours_per_week=1, weeks_available=1, team_size=1)
    v = decide(make_req(profile=p, gates=GateInput(n_sources=1, n_platforms=1, est_effort_hours=999)), CFG)
    assert v.verdict == "INSUFFICIENT_EVIDENCE"


# ---------- thresholds and floor
def test_exactly_t_go_is_go():
    v = decide(make_req(scores={d: 3.5 for d in DIMENSIONS}), CFG)  # 70.0
    assert v.score == 70.0 and v.verdict == "GO"


def test_just_below_t_go_is_pivot():
    s = {d: 3.5 for d in DIMENSIONS}
    s["learning"] = 3.0  # portfolio learning weight 20 -> 70 - 2 = 68
    v = decide(make_req(scores=s), CFG)
    assert v.verdict == "PIVOT" and v.weakest_dimension == "learning"


def test_exactly_t_no_is_pivot_and_below_is_no_go():
    assert decide(make_req(scores={d: 2.5 for d in DIMENSIONS}), CFG).verdict == "PIVOT"   # 50
    s = {d: 2.5 for d in DIMENSIONS}
    s["feasibility"] = 2.0
    assert decide(make_req(scores=s), CFG).verdict == "NO-GO"  # 47.5


def test_floor_breach_gives_pivot_even_with_high_score():
    s = {d: 5.0 for d in DIMENSIONS}
    s["competition"] = 1.0  # below floor 1.5
    v = decide(make_req(scores=s), CFG)
    assert v.score >= 70 and v.verdict == "PIVOT" and v.weakest_dimension == "competition"


def test_floor_does_not_apply_to_learning():
    s = {d: 5.0 for d in DIMENSIONS}
    s["learning"] = 1.0
    assert decide(make_req(scores=s), CFG).verdict == "GO"


# ---------- confidence
def test_low_confidence_gives_insufficient_evidence():
    v = decide(make_req(confs={d: 0.3 for d in DIMENSIONS},
                        gates=GateInput(n_sources=3, n_platforms=2, est_effort_hours=10)), CFG)
    # 0.7*0.3 + 0.3*0.6 = 0.39
    assert v.confidence == 0.39 and v.verdict == "INSUFFICIENT_EVIDENCE"


def test_abstained_scorer_gives_insufficient_evidence():
    r = make_req()
    r.scores[0] = r.scores[0].model_copy(update={"evidence_ids": []})
    v = decide(r, CFG)
    assert v.verdict == "INSUFFICIENT_EVIDENCE" and "abstained" in v.reason


# ---------- sensitivity, determinism, challenge
def test_clear_go_is_stable():
    v = decide(make_req(scores={d: 4.5 for d in DIMENSIONS}), CFG)
    assert v.verdict == "GO" and v.stability == "STABLE" and v.what_would_make_go == []


def test_deterministic_same_input_same_output():
    assert decide(make_req(), CFG).model_dump() == decide(make_req(), CFG).model_dump()


def test_objections_lower_score_capped_at_1():
    r = make_req()
    out = apply_objections(r.scores, {"competition": 3})
    comp = [s for s in out if s.dimension == "competition"][0]
    assert comp.score == 1.0  # 2.0 - min(1.0, 1.5)
    assert comp.confidence == 0.5  # 0.8 - 0.3


def test_missing_dimension_raises():
    r = make_req()
    r.scores = r.scores[:5]
    with pytest.raises(ValueError):
        decide(r, CFG)


def test_bad_weights_raise():
    bad = EngineConfig(weight_presets={**CFG.weight_presets,
                                       "portfolio": {d: 10 for d in DIMENSIONS}})
    with pytest.raises(ValueError):
        decide(make_req(), bad)


def test_gate_thresholds_come_from_config():
    req = make_req(gates=GateInput(n_sources=2, n_platforms=1, est_effort_hours=260))   # 240 h available
    assert decide(req, CFG).verdict == "INSUFFICIENT_EVIDENCE"
    loose = EngineConfig(min_sources=2, min_platforms=1)
    assert decide(req, loose).verdict == "NO-GO"                                       # now the effort gate decides
    assert decide(req, EngineConfig(min_sources=2, min_platforms=1, effort_slack=1.25)).verdict in ("GO", "PIVOT")
