import json
from pathlib import Path

from finetune import build_dataset
from finetune.dataset import PROFILES, abstain_variant, card_to_idea, coverage, example, split_by_idea, to_chat
from finetune.evaluate import metrics, table
from finetune.prompt import DIMENSIONS, SYSTEM, clean, messages

RUB = {"dimension": "competition", "version": "r1", "question": "Room left?", "anchors": {str(i): f"a{i}" for i in range(6)}}
EV = [{"evidence_id": "card_a#c0", "card_id": "card_a", "name": "Ledgerly", "quote": "invoice reminders", "source": "github"}]


def make(idea_n, dim="competition", score=3.0):
    return example(f"ft_{idea_n}", {"title": f"T{idea_n}", "problem": "p"}, PROFILES[0], EV, dim, RUB,
                   {"score": score, "confidence": 0.7, "evidence_ids": ["card_a#c0"], "reason": "r"}, "test")


def test_prompt_contains_rubric_ids_and_system_rules():
    m = messages({"title": "PayNudge"}, PROFILES[0], EV, "competition", RUB)
    assert m[0]["content"] == SYSTEM and "card_a#c0" in m[1]["content"] and "Room left?" in m[1]["content"]


def test_clean_snaps_and_drops_invented_ids():
    assert clean({"score": 3.7, "confidence": 1.4, "evidence_ids": ["card_a#c0", "fake#c0"], "reason": "x"}, {"card_a#c0"}) == \
        {"score": 3.5, "confidence": 1.0, "evidence_ids": ["card_a#c0"], "reason": "x"}
    assert clean({"score": 5, "evidence_ids": ["fake#c0"]}, {"card_a#c0"})["evidence_ids"] == []


def test_split_by_idea_has_no_leakage_and_keeps_variants_together():
    rows = [make(i, d) for i in range(20) for d in DIMENSIONS]
    rows.append(abstain_variant(make(3), EV, RUB))
    train, test = split_by_idea(rows)
    tr = {r["idea_id"].removesuffix("_noev") for r in train}
    te = {r["idea_id"].removesuffix("_noev") for r in test}
    assert not tr & te and len(te) == 4 and len(train) + len(test) == len(rows)


def test_abstain_variant_target():
    v = abstain_variant(make(1), EV, RUB)
    assert v["target"]["evidence_ids"] == [] and v["target"]["score"] == 0 and v["idea_id"] == "ft_1_noev"


def test_coverage_and_chat_format():
    rows = [make(1, score=s) for s in (0, 1, 2, 3, 4, 5)]
    cov = coverage(rows)
    assert cov["by_level"] == {i: 1 for i in range(6)} and cov["by_dimension"]["competition"] == 6
    chat = to_chat(rows[0])["messages"]
    assert chat[-1]["role"] == "assistant" and json.loads(chat[-1]["content"])["score"] == 0


def test_card_to_idea():
    assert card_to_idea({"name": "X", "summary": "s", "text": "t" * 500})["solution"] == "t" * 300


def test_metrics_and_table():
    rows = [{"target": 3.0, "valid_json": True, "pred": {"score": 3.5}, "ids_real": True, "latency_ms": 100, "cost": 0.0},
            {"target": 1.0, "valid_json": True, "pred": {"score": 3.0}, "ids_real": False, "latency_ms": 300, "cost": 0.0},
            {"target": 2.0, "valid_json": False, "latency_ms": None, "cost": 0.0}]
    m = metrics(rows)
    assert m["mae"] == 1.25 and m["within_1"] == 0.5 and m["valid_json"] == 0.667 and m["real_evidence_ids"] == 0.5
    assert "| tuned | 1.25 |" in table({"tuned": m})


def test_apply_checks_marks_human_scores(tmp_path, monkeypatch):
    monkeypatch.setattr(build_dataset, "OUT", tmp_path)
    (tmp_path / "test.jsonl").write_text(json.dumps(make(1)) + "\n" + json.dumps(make(2)) + "\n")
    csv_path = Path(tmp_path / "h.csv")
    csv_path.write_text("id,human_score,checked_by\nft_1:competition,2.2,mehak\nft_2:competition,,\n")
    build_dataset.apply_checks(str(csv_path))
    rows = [json.loads(line) for line in (tmp_path / "test.jsonl").open()]
    assert rows[0]["checked"] and rows[0]["target"]["score"] == 2.0 and rows[0]["draft_score"] == 3.0
    assert not rows[1]["checked"]


def test_chat_retries_without_json_mode_and_parses_text(monkeypatch):
    from finetune import chat

    class R:
        def __init__(self, status, text, body=None):
            self.status_code, self.text, self._b, self.headers = status, text, body, {}

        def json(self):
            return self._b
    sent = []
    replies = [R(400, '{"error":{"message":"Failed to validate JSON"}}'),
               R(200, "", {"choices": [{"message": {"content": 'Here: {"score": 4}'}}], "usage": {}})]
    monkeypatch.setattr(chat.httpx, "post", lambda *a, **k: sent.append(dict(k["json"])) or replies.pop(0))
    out, info = chat.chat_json([{"role": "user", "content": "x"}], model="openai/gpt-oss-120b", api_key="k")
    assert out == {"score": 4} and info["valid_json"]
    assert "response_format" in sent[0] and "response_format" not in sent[1] and sent[0]["reasoning_effort"] == "low"


def test_clean_normalizes_bracketed_ids_and_keeps_optional_dimensions():
    assert clean({"score": 3, "evidence_ids": ["[card_a#c0]"]}, {"card_a#c0"})["evidence_ids"] == ["card_a#c0"]
    r = clean({"score": 4, "confidence": 0.9, "evidence_ids": [], "reason": "small CRUD app"}, {"card_a#c0"}, "feasibility")
    assert r == {"score": 4.0, "confidence": 0.6, "evidence_ids": [], "reason": "small CRUD app"}
    assert clean({"score": 4, "evidence_ids": []}, {"card_a#c0"}, "competition")["reason"].startswith("abstained")


def test_redraft_replaces_abstained_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(build_dataset, "OUT", tmp_path)
    monkeypatch.setenv("LLM_API_KEY", "k")
    ab = make(1, "feasibility")
    ab["target"] = {"score": 0.0, "confidence": 0.0, "evidence_ids": [], "reason": "abstained: no supporting evidence"}
    ok = make(2)
    (tmp_path / "all.jsonl").write_text(json.dumps(ab) + "\n" + json.dumps(ok) + "\n")
    calls = []
    monkeypatch.setattr(build_dataset, "chat_json", lambda m, api_key=None: calls.append(1) or
                        ({"score": 3.5, "confidence": 0.8, "evidence_ids": [], "reason": "doable"}, {"valid_json": True}))
    monkeypatch.setattr(build_dataset, "RUBRICS", {d: RUB for d in DIMENSIONS})
    build_dataset.redraft()
    rows = [json.loads(line) for line in (tmp_path / "all.jsonl").open()]
    assert len(calls) == 1 and rows[0]["target"]["score"] == 3.5 and rows[0]["redrafted"]
    assert rows[1]["target"]["score"] == 3.0 and "square brackets" in rows[1]["messages"][0]["content"]
