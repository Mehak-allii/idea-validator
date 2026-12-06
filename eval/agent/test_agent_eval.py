import json

import tune_thresholds as tt
from run_eval import confusion


def test_confusion_counts_other():
    cm = confusion([{"expected": "GO", "got": "GO"}, {"expected": "GO", "got": "FAILED"}])
    assert cm["GO"]["GO"] == 1 and cm["GO"]["OTHER"] == 1


def test_threshold_replay_respects_gates_and_floor():
    dims = {d: 3.0 for d in tt.FIRST_FIVE}
    assert tt.classify({"got": "INSUFFICIENT_EVIDENCE", "score": 80}, 70, 50, 1.5) == "INSUFFICIENT_EVIDENCE"
    assert tt.classify({"got": "PIVOT", "score": 72, "dims": dims}, 70, 50, 1.5) == "GO"
    assert tt.classify({"got": "GO", "score": 72, "dims": {**dims, "risk": 1.0}}, 70, 50, 1.5) == "PIVOT"
    assert tt.classify({"got": "PIVOT", "score": 45, "dims": dims}, 70, 50, 1.5) == "NO-GO"


def test_tuning_writes_report(tmp_path, monkeypatch):
    rows = [{"expected": "GO", "got": "PIVOT", "score": 66, "dims": {}}, {"expected": "PIVOT", "got": "PIVOT", "score": 58, "dims": {}}]
    monkeypatch.setattr(tt, "make_replayer", lambda: None)
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"results": rows}))
    monkeypatch.setattr(tt, "ROOT", tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "verdict.json").write_text(json.dumps({"t_go": 70, "t_no": 50, "floor": 1.5}))
    tt.main([str(p)])
    text = (tmp_path / "eval" / "results" / "threshold_tuning.md").read_text()
    assert "After (best): t_go=65" in text and "accuracy 1.0" in text and "false GO on NO-GO ideas: 0" in text


def test_exact_replay_through_m11_uses_gate_settings():
    replay = tt.make_replayer()
    req = {"idea_id": "x", "profile": {"goal": "portfolio", "hours_per_week": 10, "weeks_available": 12, "team_size": 2},
           "gates": {"n_sources": 2, "n_platforms": 1, "est_effort_hours": 100},
           "scores": [{"dimension": d, "score": 4, "confidence": 0.8, "evidence_ids": [f"c_{d}#c0"]}
                      for d in ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]]}
    base = {"t_go": 70, "t_no": 50, "floor": 1.5}
    row = {"expected": "GO", "got": "INSUFFICIENT_EVIDENCE", "verdict_request": req}
    assert replay(row, {}, base) == "INSUFFICIENT_EVIDENCE"
    assert replay(row, {"min_sources": 2, "min_platforms": 1}, base) == "GO"
