"""M3 Orchestrator: the run state machine (Guide 3.3).

validate: input_check -> clarify -> retrieve -> score -> critic -> verdict
what-if:  rescore (only the changed dimensions) -> critic -> verdict          (new version)
challenge: verdict (score -0.5 / confidence -0.1 per accepted objection, max 2) (new version)
discover: discover (M8 ideas + debate)

Every step is traced (start/end, time, spend). Budgets cap tokens, pages, steps and cost; going over
pauses the run (status awaiting_approval) until the user approves. Runs are saved after every step,
so any replica can serve the live event stream.
"""
from __future__ import annotations

import hashlib
import os
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from . import clients
from .budget import Budget

TERMINAL = {"done", "failed", "rejected", "awaiting_approval", "needs_clarification"}
VALIDATE_STEPS = ["input_check", "clarify", "retrieve", "score", "critic", "verdict"]
WHATIF_STEPS = ["rescore", "critic", "verdict"]
EST_SCORE_TOKENS = 12000
FEAS_KEYS = {"hours_per_week", "weeks_available", "team_size", "skills", "compute"}
MIN_OVERLAP = int(os.getenv("EVIDENCE_MIN_OVERLAP", "2"))
WORD = re.compile(r"[a-z0-9]+")
STOP = set("a an the and or of to for in on with by is are be this that it its as at from your you our we can will not no more "
           "most very has have had was were they them their than then so if into about app apps tool tools platform simple easy "
           "help helps using use make makes based new best free online web".split())


def key_words(text: str) -> set[str]:
    out = set()
    for w in WORD.findall(text.lower()):
        if len(w) > 2 and w not in STOP:
            out.add(w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


def relevant(evidence: list[dict], idea: dict, min_overlap: int = MIN_OVERLAP, top_rank: int = 3) -> list[dict]:
    """The search always returns something, so only count evidence that is about this idea: it shares
    min_overlap key words with the idea, or one key word and was ranked in the top results of a query."""
    iw = key_words(idea_text(idea))
    out = []
    for e in evidence:
        n = len(iw & key_words(f"{e.get('name', '')} {e.get('quote', '')}"))
        if n >= min_overlap or (n >= 1 and e.get("_rank", 99) <= top_rank):
            out.append(e)
    return out


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def idea_text(idea: dict) -> str:
    return " ".join(str(idea.get(k, "")) for k in ("title", "problem", "customer", "solution")).strip()


def idea_id_for(user_id: str, idea: dict) -> str:
    return "idea_" + hashlib.sha1(f"{user_id}|{idea.get('title', '').strip().lower()}".encode()).hexdigest()[:10]


def new_run(kind: str, user_id: str, **fields: Any) -> dict:
    return {"run_id": "run_" + uuid.uuid4().hex[:12], "kind": kind, "user_id": user_id, "version": 1,
            "parent_run_id": None, "status": "queued", "created_at": now(), "trace": [], "challenges": [],
            "budget": Budget().to_dict(), "next_step": 0, "steps": VALIDATE_STEPS if kind == "validate" else ["discover"],
            **fields}


class Orchestrator:
    def __init__(self, store, c=clients, runner: Optional[Callable[[Callable[[], None]], Any]] = None):
        self.store = store
        self.c = c
        self.runner = runner or (lambda fn: fn())

    # ------------------------------------------------------------------ events
    def emit(self, run: dict, step: str, status: str, detail: Any = None, ms: Optional[int] = None) -> None:
        ev = {"run_id": run["run_id"], "seq": len(run["trace"]), "step": step, "status": status, "ts": now(),
              "ms": ms, "detail": detail, "spend": dict(run["budget"]["spent"])}
        run["trace"].append(ev)
        self.store.save(run)
        self.c.emit_trace({**ev, "kind": run["kind"], "user_id": run["user_id"], "version": run.get("version")})

    # ------------------------------------------------------------------ driver
    def start(self, run: dict) -> dict:
        self.store.save(run)
        self.runner(lambda: self.execute(run["run_id"]))
        return run

    def execute(self, run_id: str) -> None:
        run = self.store.get(run_id)
        if run is None:
            return
        run["status"] = "running"
        while run["next_step"] < len(run["steps"]):
            step = run["steps"][run["next_step"]]
            budget = Budget.from_dict(run["budget"])
            over = budget.would_exceed(steps=1)
            if over:
                self.pause(run, step, over)
                return
            t0 = time.time()
            self.emit(run, step, "started")
            try:
                outcome = getattr(self, f"step_{step}")(run, budget)
            except Exception as e:  # a module failed: record it and stop cleanly
                run["budget"] = budget.to_dict()
                run["status"], run["error"] = "failed", f"{step}: {e.__class__.__name__}: {str(e)[:300]}"
                self.emit(run, step, "failed", run["error"], int((time.time() - t0) * 1000))
                return
            budget.record(steps=1)
            run["budget"] = budget.to_dict()
            if outcome == "pause":
                return
            if outcome == "stop":
                self.emit(run, step, "done", run.get("stop_detail"), int((time.time() - t0) * 1000))
                return
            run["next_step"] += 1
            self.emit(run, step, "done", run.get("step_detail"), int((time.time() - t0) * 1000))
            run.pop("step_detail", None)
        run["status"] = "done"
        self.emit(run, "run", "done", {"verdict": (run.get("verdict") or {}).get("verdict")})

    def pause(self, run: dict, step: str, why: str) -> str:
        run["status"] = "awaiting_approval"
        run["approval"] = {"step": step, "reason": why, "spent": run["budget"]["spent"]}
        self.emit(run, step, "paused", run["approval"])
        return "pause"

    def approve(self, run_id: str) -> dict:
        run = self.store.get(run_id)
        if not run or run["status"] != "awaiting_approval":
            raise ValueError("run is not waiting for approval")
        b = Budget.from_dict(run["budget"])
        b.approve()
        run["budget"] = b.to_dict()
        run["status"] = "queued"
        run.pop("approval", None)
        self.emit(run, "approval", "done", {"new_limits": {k: v for k, v in run["budget"].items() if k != "spent"}})
        self.runner(lambda: self.execute(run_id))
        return run

    # ------------------------------------------------------------------ validate steps
    def step_input_check(self, run: dict, b: Budget) -> str:
        r = self.c.input_check(idea_text(run["idea"]))
        if not r["ok"]:
            run["status"], run["rejection"] = "rejected", r["reasons"]
            run["stop_detail"] = r
            return "stop"
        return "next"

    def step_clarify(self, run: dict, b: Budget) -> str:
        if run.get("answers") is not None:
            return "next"
        idea, qs = run["idea"], []
        if not idea.get("customer", "").strip():
            qs.append({"field": "customer", "question": "Who exactly is the customer (be specific: who, where)?"})
        if len(idea.get("problem", "").split()) < 5:
            qs.append({"field": "problem", "question": "What problem do they have, and how do they handle it today?"})
        if len(idea.get("solution", "").split()) < 4:
            qs.append({"field": "solution", "question": "What would the first working version do?"})
        if not qs:
            return "next"
        run["status"], run["questions"] = "needs_clarification", qs[:3]
        run["stop_detail"] = {"questions": run["questions"]}
        return "stop"

    def step_retrieve(self, run: dict, b: Budget) -> str:
        i = run["idea"]
        queries = list(dict.fromkeys(q.strip() for q in [f"{i.get('title', '')} {i.get('problem', '')}",
                                                         f"{i.get('problem', '')} {i.get('customer', '')}",
                                                         i.get("solution", ""), f"{i.get('customer', '')} {i.get('title', '')}"]
                                     if len(q.split()) >= 2))
        over = b.would_exceed(pages=len(queries), steps=0)
        if over:
            return self.pause(run, "retrieve", over)
        best: dict[str, dict] = {}
        for q in queries:
            for rank, item in enumerate(self.c.search(q, k=8), 1):
                if item["card_id"] not in best:
                    best[item["card_id"]] = {**item, "_rank": rank}
                else:
                    best[item["card_id"]]["_rank"] = min(best[item["card_id"]]["_rank"], rank)
        b.record(pages=len(queries))
        evidence = [{k: v for k, v in e.items() if k != "_rank"} for e in relevant(list(best.values()), run["idea"])][:24]
        run["evidence"] = evidence
        run["gate_stats"] = {"n_sources": len(evidence), "n_platforms": len({e["source"] for e in evidence})}
        run["step_detail"] = {"queries": len(queries), "retrieved": len(best), "relevant": len(evidence), **run["gate_stats"]}
        return "next"

    def _apply_scores(self, run: dict, res: dict, b: Budget) -> None:
        u = res.get("usage", {})
        b.record(tokens=u.get("prompt_tokens", 0) + u.get("completion_tokens", 0), cost_usd=u.get("cost_usd", 0))
        by_dim = {s["dimension"]: s for s in run.get("scores", [])}
        for s in res["scores"]:
            s.pop("features", None)
            by_dim[s["dimension"]] = s
        run["scores"] = list(by_dim.values())
        for k in ("est_effort_hours", "duplicate_product", "risk_blocker"):
            if k in res:
                run.setdefault("gate_extra", {})[k] = res[k]
        run["model"] = res.get("model")
        run["rubrics_version"] = res.get("rubrics_version", run.get("rubrics_version"))
        run["step_detail"] = {"dimensions": [s["dimension"] for s in res["scores"]], "usage": u,
                              "fallbacks": res.get("fallbacks", 0),
                              "scores": {s["dimension"]: s["score"] for s in run["scores"]},
                              "abstained": [s["dimension"] for s in res["scores"] if not s["evidence_ids"]]}

    def step_score(self, run: dict, b: Budget) -> str:
        over = b.would_exceed(tokens=EST_SCORE_TOKENS, steps=0)
        if over:
            return self.pause(run, "score", over)
        self._apply_scores(run, self.c.score(run["idea"], run["profile"], run.get("evidence", [])), b)
        return "next"

    def step_rescore(self, run: dict, b: Budget) -> str:
        dims = run.get("rescore") or []
        if not dims:
            run["step_detail"] = {"dimensions": [], "note": "only weights changed; no scorer re-run"}
            return "next"
        over = b.would_exceed(tokens=EST_SCORE_TOKENS // 2, steps=0)
        if over:
            return self.pause(run, "rescore", over)
        self._apply_scores(run, self.c.score(run["idea"], run["profile"], run.get("evidence", []), dims), b)
        return "next"

    def step_critic(self, run: dict, b: Budget) -> str:
        items = [{"dimension": s["dimension"], "reason": s.get("reason", ""), "evidence_ids": s["evidence_ids"]}
                 for s in run["scores"] if s["evidence_ids"]]
        unsupported = self.c.claims(items, run.get("evidence", []), run.get("idea")) if items else []
        for s in run["scores"]:
            if s["dimension"] in unsupported:
                s.update(score=0.0, confidence=0.0, evidence_ids=[], reason="removed by critic: claim not supported by cited evidence")
        run["step_detail"] = {"checked": len(items), "unsupported": unsupported}
        return "next"

    def step_verdict(self, run: dict, b: Budget) -> str:
        p, g, x = run["profile"], run.get("gate_stats", {}), run.get("gate_extra", {})
        req = {
            "idea_id": run["idea_id"], "version": run["version"], "run_id": run["run_id"],
            "rubrics_version": run.get("rubrics_version") or "r1",
            "profile": {"user_id": run["user_id"], "goal": p.get("goal", "portfolio"),
                        "hours_per_week": p.get("hours_per_week", 10), "weeks_available": p.get("weeks_available", 12),
                        "team_size": p.get("team_size", 1), "skills": p.get("skills", []), "compute": p.get("compute", "laptop")},
            "gates": {"n_sources": g.get("n_sources", 0), "n_platforms": g.get("n_platforms", 0),
                      "est_effort_hours": x.get("est_effort_hours", 0), "risk_blocker": x.get("risk_blocker"),
                      "duplicate_product": x.get("duplicate_product")},
            "scores": [{k: s.get(k) for k in ("dimension", "score", "confidence", "evidence_ids", "reason", "rubric_version", "model")}
                       for s in run["scores"]],
        }
        run["verdict_request"] = req  # recorded so M13 can replay the deterministic verdict step
        run["verdict"] = self.c.verdict(req)
        run["step_detail"] = {"verdict": run["verdict"]["verdict"], "score": run["verdict"].get("score"),
                              "stability": run["verdict"].get("stability")}
        return "next"

    # ------------------------------------------------------------------ discover
    def step_discover(self, run: dict, b: Budget) -> str:
        over = b.would_exceed(tokens=6000 * run.get("n", 4), steps=0)
        if over:
            return self.pause(run, "discover", over)
        res = self.c.ideas(run["profile"], run.get("n", 4), run.get("niche"))
        u = res.get("usage", {})
        b.record(tokens=u.get("prompt_tokens", 0) + u.get("completion_tokens", 0), cost_usd=u.get("cost_usd", 0),
                 pages=sum(r.get("rounds", 1) for r in res["kept"] + res["dropped"]))
        run["discover"] = res
        run["step_detail"] = {"kept": len(res["kept"]), "dropped": len(res["dropped"])}
        return "next"

    # ------------------------------------------------------------------ public actions
    def validate(self, user_id: str, idea: dict, profile: dict, profile_version: int = 1, answers: Optional[dict] = None) -> dict:
        run = new_run("validate", user_id, idea=idea, profile=profile, profile_version=profile_version,
                      idea_id=idea_id_for(user_id, idea), answers=answers)
        return self.start(run)

    def discover(self, user_id: str, profile: dict, n: int = 4, niche: Optional[str] = None) -> dict:
        return self.start(new_run("discover", user_id, profile=profile, n=n, niche=niche))

    def answer(self, run_id: str, answers: dict) -> dict:
        run = self.store.get(run_id)
        if not run or run["status"] != "needs_clarification":
            raise ValueError("run is not waiting for answers")
        for q in run.get("questions", []):
            a = str(answers.get(q["field"], "")).strip()
            if a:
                run["idea"][q["field"]] = (run["idea"].get(q["field"], "") + " " + a).strip()
        run["answers"], run["status"] = answers, "queued"
        self.emit(run, "clarify", "info", {"answers": answers})
        self.runner(lambda: self.execute(run_id))
        return run

    def _child(self, parent: dict, **changes: Any) -> dict:
        child = {k: v for k, v in parent.items() if k not in ("trace", "status", "verdict", "approval", "error", "stop_detail")}
        child.update(run_id="run_" + uuid.uuid4().hex[:12], version=parent["version"] + 1, parent_run_id=parent["run_id"],
                     status="queued", created_at=now(), trace=[], budget=Budget().to_dict(), next_step=0, **changes)
        return child

    def whatif(self, run_id: str, profile: Optional[dict] = None, idea: Optional[dict] = None) -> dict:
        parent = self.store.get(run_id)
        if not parent or parent["kind"] != "validate" or parent["status"] != "done":
            raise ValueError("what-if needs a finished validation run")
        new_profile = {**parent["profile"], **(profile or {})}
        new_idea = {**parent["idea"], **(idea or {})}
        changed_p = {k for k in new_profile if new_profile.get(k) != parent["profile"].get(k)}
        changed_i = {k for k in new_idea if new_idea.get(k) != parent["idea"].get(k)}
        if changed_i:
            child = self._child(parent, idea=new_idea, profile=new_profile, steps=VALIDATE_STEPS, answers={},
                                whatif={"idea": sorted(changed_i), "profile": sorted(changed_p)})
        else:
            dims = (["feasibility"] if changed_p & FEAS_KEYS else []) + (["learning"] if changed_p & {"goal", "skills"} else [])
            child = self._child(parent, profile=new_profile, steps=WHATIF_STEPS, rescore=dims,
                                whatif={"profile": sorted(changed_p), "rescored": dims})
        return self.start(child)

    def challenge(self, run_id: str, dimension: str, objection: str, evidence_ids: Optional[list[str]] = None) -> dict:
        parent = self.store.get(run_id)
        if not parent or parent["kind"] != "validate" or parent["status"] != "done":
            raise ValueError("challenge needs a finished validation run")
        cur = next((s for s in parent["scores"] if s["dimension"] == dimension), None)
        if cur is None:
            raise ValueError(f"unknown dimension {dimension}")
        res = self.c.challenge({"dimension": dimension, "objection": objection, "evidence_ids": evidence_ids or [],
                                "idea": parent["idea"], "evidence": parent.get("evidence", []), "current_reason": cur.get("reason", "")})
        record = {"dimension": dimension, "objection": objection, "accepted": res["accepted"], "reason": res["reason"], "ts": now()}
        prior = sum(1 for c in parent.get("challenges", []) if c["dimension"] == dimension and c["accepted"] and c.get("applied"))
        if not res["accepted"] or prior >= 2:
            record["applied"] = False
            if res["accepted"]:
                record["reason"] += " (limit reached: at most 2 accepted objections per dimension)"
            parent.setdefault("challenges", []).append(record)
            self.store.save(parent)
            return {"accepted": res["accepted"], "applied": False, "reason": record["reason"], "run_id": parent["run_id"]}
        record["applied"] = True
        scores = []
        for s in parent["scores"]:
            s = dict(s)
            if s["dimension"] == dimension:
                s["score"] = max(0.0, s["score"] - 0.5)
                s["confidence"] = round(max(0.0, s["confidence"] - 0.1), 2)
                s["reason"] = f"{s.get('reason', '')} [challenge accepted: {objection[:120]}]"
            scores.append(s)
        child = self._child(parent, scores=scores, steps=["verdict"], challenges=parent.get("challenges", []) + [record])
        self.start(child)
        return {"accepted": True, "applied": True, "reason": res["reason"], "run_id": child["run_id"]}
