"""M10t step 1: build the labelled dataset from the real knowledge base.

  python -m finetune.build_dataset --ideas 60          draft labels with the hosted model (resumable)
  python -m finetune.build_dataset --split             split by idea + write the hand-check sheet
  python -m finetune.build_dataset --apply-checks data/finetune/handcheck.csv
                                                       put human scores into the test set (checked=true)

Needs: DATABASE_URL (Postgres port-forward), KB_URL (kb port-forward), LLM_API_KEY (Groq).
Drafting runs on the laptop (an offline job, not a cluster module), so it calls Groq directly.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
import time
from pathlib import Path

import httpx

from .chat import ChatError, chat_json
from .dataset import PROFILES, abstain_variant, card_to_idea, coverage, example, split_by_idea, to_chat
from .prompt import DIMENSIONS, clean, messages

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data" / "finetune"
RUBRICS = {json.loads(p.read_text())["dimension"]: json.loads(p.read_text()) for p in (ROOT / "rubrics").glob("*.json")}


def sample_cards(n: int, seed: int = 7) -> list[dict]:
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        rows = conn.execute("SELECT id, name, summary, text, source, niche_tags FROM cards "
                         "WHERE length(summary) > 30 ORDER BY id").fetchall()
    cards = [dict(zip(["id", "name", "summary", "text", "source", "niche_tags"], r)) for r in rows]
    rnd = random.Random(seed)
    by_source: dict[str, list[dict]] = {}
    for c in cards:
        by_source.setdefault(c["source"], []).append(c)
    picked: list[dict] = []
    while len(picked) < n and any(by_source.values()):
        for src in sorted(by_source):
            if by_source[src] and len(picked) < n:
                picked.append(by_source[src].pop(rnd.randrange(len(by_source[src]))))
    return picked


def evidence_for(card: dict, k: int = 7) -> list[dict]:
    """Search the knowledge base; retry a few times because a port-forward can drop for a moment."""
    for attempt in range(5):
        try:
            r = httpx.post(f"{os.getenv('KB_URL', 'http://localhost:8016')}/search",
                           json={"query": f"{card['name']} {card['summary']}", "k": k}, timeout=120)
            r.raise_for_status()
            return [i for i in r.json()["items"] if i["card_id"] != card["id"]][:6]
        except httpx.HTTPError as e:
            if attempt == 4:
                sys.exit(f"Stopped: knowledge base not reachable ({e.__class__.__name__}). Progress is saved. "
                         "Restart the kb port-forward and run the same command again.")
            print(f"kb not reachable ({e.__class__.__name__}), retrying in {5 * (attempt + 1)}s", file=sys.stderr)
            time.sleep(5 * (attempt + 1))
    return []


def draft(n_ideas: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "all.jsonl"
    done = {json.loads(line)["id"] for line in path.open()} if path.exists() else set()
    key = os.environ["LLM_API_KEY"]
    cards = sample_cards(n_ideas)
    pool = [c for c in sample_cards(n_ideas * 3, seed=99) if c["id"] not in {x["id"] for x in cards}]
    with path.open("a") as f:
        for i, card in enumerate(cards):
            idea_id = f"ft_{card['id']}"
            profile = PROFILES[i % len(PROFILES)]
            ev = None
            for dim in DIMENSIONS:
                if f"{idea_id}:{dim}" in done:
                    continue
                ev = ev or evidence_for(card)
                idea = card_to_idea(card)
                src = f"hosted-draft:{os.getenv('DRAFT_MODEL', 'openai/gpt-oss-120b')}"
                ex = example(idea_id, idea, profile, ev, dim, RUBRICS[dim], {}, src)
                try:
                    out, info = chat_json(ex["messages"], api_key=key)
                    ex["target"] = clean(out, {e["evidence_id"] for e in ev}, dim) if info["valid_json"] else None
                except ChatError as e:
                    if "rate limited" in str(e):
                        sys.exit(f"Stopped: {e}\nProgress is saved. Run the same command again later, "
                                 "or set DRAFT_MODEL to another model from your Groq list.")
                    print(f"skip {ex['id']}: {e}", file=sys.stderr)
                    continue
                except (KeyError, ValueError) as e:
                    print(f"skip {ex['id']}: {e}", file=sys.stderr)
                    continue
                if ex["target"] is None:
                    continue
                f.write(json.dumps(ex) + "\n")
                f.flush()
                if dim == "competition" and i % 6 == 0:  # ~10% abstain examples with unrelated evidence
                    unrelated_card = pool[i % len(pool)]
                    unrelated = evidence_for(unrelated_card)[:3]
                    f.write(json.dumps(abstain_variant(ex, unrelated, RUBRICS[dim])) + "\n")
            print(f"[{i + 1}/{len(cards)}] {card['name'][:50]}")
    rows = [json.loads(line) for line in path.open()]
    print(json.dumps(coverage(rows), indent=1))


def redraft() -> None:
    """Re-ask the hosted model for rows that abstained although evidence was given (old id/prompt bug).
    Every row gets the current prompt. Progress is saved after each row, so it can be run again."""
    path = OUT / "all.jsonl"
    rows = [json.loads(line) for line in path.open()]
    key = os.environ["LLM_API_KEY"]
    todo = [r for r in rows if r["label_source"] != "rule:abstain-augmentation" and not r.get("redrafted")
            and r["target"]["reason"].startswith("abstained")]
    print(f"{len(todo)} abstained rows to redraft (of {len(rows)})")

    def save() -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
        tmp.replace(path)

    for r in rows:
        r["messages"] = messages(r["idea"], r["profile"], r["evidence"], r["dimension"], RUBRICS[r["dimension"]])
    save()
    for n, r in enumerate(todo, 1):
        try:
            out, info = chat_json(r["messages"], api_key=key)
        except ChatError as e:
            if "rate limited" in str(e):
                save()
                sys.exit(f"Stopped: {e}\nProgress is saved ({n - 1} redrafted). Run the same command again later, "
                         "or set DRAFT_MODEL to another model from your Groq list.")
            print(f"skip {r['id']}: {e}", file=sys.stderr)
            continue
        if info["valid_json"] and "score" in out:
            r["target"] = clean(out, {e["evidence_id"] for e in r["evidence"]}, r["dimension"])
            r["label_source"] = f"hosted-draft:{os.getenv('DRAFT_MODEL', 'openai/gpt-oss-120b')}"
        r["redrafted"] = True
        save()
        print(f"[{n}/{len(todo)}] {r['id']} -> {r['target']['score']} {'(abstained)' if not r['target']['evidence_ids'] else ''}")
    left = sum(r["target"]["reason"].startswith("abstained") for r in rows if r["label_source"] != "rule:abstain-augmentation")
    print(f"done; {left} rows still abstain (real 'no evidence' cases)")
    print(json.dumps(coverage(rows), indent=1))


def split() -> None:
    rows = [json.loads(line) for line in (OUT / "all.jsonl").open()]
    train, test = split_by_idea(rows)
    (OUT / "train.jsonl").write_text("".join(json.dumps(r) + "\n" for r in train))
    (OUT / "test.jsonl").write_text("".join(json.dumps(r) + "\n" for r in test))
    (OUT / "train_chat.jsonl").write_text("".join(json.dumps(to_chat(r)) + "\n" for r in train))
    with (OUT / "handcheck.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "dimension", "idea", "evidence (first 3)", "draft_score", "draft_reason", "human_score", "checked_by"])
        for r in test:
            ev = " || ".join(f"{e['name']}: {e['quote'][:90]}" for e in r["evidence"][:3])
            w.writerow([r["id"], r["dimension"], f"{r['idea']['title']}: {r['idea']['problem'][:120]}", ev,
                        r["target"]["score"], r["target"]["reason"], "", ""])
    print(json.dumps({"train": coverage(train), "test": coverage(test)}, indent=1))
    print(f"hand-check sheet: {OUT / 'handcheck.csv'} ({len(test)} rows)")


def apply_checks(csv_path: str) -> None:
    checks = {r["id"]: r for r in csv.DictReader(open(csv_path, newline="", encoding="utf-8-sig"))
              if r.get("human_score", "").strip() != ""}
    test = [json.loads(line) for line in (OUT / "test.jsonl").open()]
    n = 0
    for r in test:
        c = checks.get(r["id"])
        if c:
            human = max(0.0, min(5.0, round(float(c["human_score"]) * 2) / 2))
            r["draft_score"] = r["target"]["score"]
            r["target"]["score"] = human
            r["checked"], r["checked_by"] = True, c.get("checked_by", "")
            n += 1
    (OUT / "test.jsonl").write_text("".join(json.dumps(r) + "\n" for r in test))
    print(f"applied {n} human checks; {sum(r['checked'] for r in test)} of {len(test)} test examples are checked")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--ideas", type=int)
    p.add_argument("--split", action="store_true")
    p.add_argument("--redraft", action="store_true", help="re-ask rows that abstained although evidence was given")
    p.add_argument("--apply-checks")
    a = p.parse_args()
    if a.ideas:
        draft(a.ideas)
    if a.redraft:
        redraft()
    if a.split:
        split()
    if a.apply_checks:
        apply_checks(a.apply_checks)
    return 0


if __name__ == "__main__":
    sys.exit(main())
