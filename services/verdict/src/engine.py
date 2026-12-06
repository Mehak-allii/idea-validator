"""M11 Verdict Engine.

Plain, deterministic code. No LLM. Same input -> same output.
Implements Project Description Section 5: gates, weighted score,
confidence, thresholds/floor, sensitivity check, what-would-make-GO,
and the challenge adjustment.
"""
from __future__ import annotations

from typing import Any, Optional, cast

from .models import (
    DIMENSIONS,
    DimensionScore,
    EngineConfig,
    GateInput,
    Profile,
    Stability,
    Verdict,
    VerdictLabel,
    VerdictRequest,
    WhatIfChange,
)

FIRST_FIVE = DIMENSIONS[:5]  # floor applies to these (not learning)


# ---------------------------------------------------------------- helpers
def weights_for(profile: Profile, cfg: EngineConfig) -> dict[str, float]:
    w = cfg.weight_presets[profile.goal]
    total = sum(w.values())
    if abs(total - 100) > 1e-6:
        raise ValueError(f"weights for goal '{profile.goal}' must add to 100, got {total}")
    return dict(w)


def weighted_score(scores: dict[str, float], weights: dict[str, float]) -> float:
    """Sum of weight x score (0-5), scaled to 0-100."""
    return round(sum(weights[d] * scores[d] for d in DIMENSIONS) / 5.0, 4)


def overall_confidence(confidences: dict[str, float], n_sources: int) -> float:
    mean_conf = sum(confidences.values()) / len(confidences)
    return round(0.7 * mean_conf + 0.3 * min(1.0, n_sources / 5.0), 4)


def classify(score: float, scores: dict[str, float], cfg: EngineConfig) -> str:
    breach = any(scores[d] < cfg.floor for d in FIRST_FIVE)
    if score < cfg.t_no:
        return "NO-GO"
    if score >= cfg.t_go and not breach:
        return "GO"
    return "PIVOT"


def weakest(scores: dict[str, float], weights: dict[str, float]) -> str:
    # lowest score; tie -> higher weight (it costs more); tie -> fixed order
    return min(DIMENSIONS, key=lambda d: (scores[d], -weights[d], DIMENSIONS.index(d)))


def shift_weight(weights: dict[str, float], dim: str, factor: float) -> dict[str, float]:
    """Move one weight by factor; share the difference among the others in proportion."""
    new = dict(weights)
    old = weights[dim]
    new_val = old * factor
    diff = old - new_val  # positive -> freed points to give away
    others = [d for d in DIMENSIONS if d != dim]
    others_total = sum(weights[d] for d in others)
    for d in others:
        new[d] = weights[d] + diff * (weights[d] / others_total)
    new[dim] = new_val
    return new


# ---------------------------------------------------------------- gates
def check_gates(g: GateInput, profile: Profile, scores: dict[str, float],
                cfg: Optional[EngineConfig] = None) -> tuple[dict, Optional[str], Optional[str]]:
    """Returns (gates, failed_verdict, reason). Order matters: first failure decides."""
    cfg = cfg or EngineConfig()
    gates = {"evidence": "pass", "feasibility": "pass", "risk": "pass", "duplicate": "pass"}
    ns, npf = cfg.min_sources, cfg.min_platforms
    if g.n_sources < ns or g.n_platforms < npf:
        gates["evidence"] = "fail"
        missing = []
        if g.n_sources < ns:
            missing.append(f"{ns - g.n_sources} more independent source(s) (have {g.n_sources}, need {ns})")
        if g.n_platforms < npf:
            missing.append(f"{npf - g.n_platforms} more platform(s) (have {g.n_platforms}, need {npf})")
        return gates, "INSUFFICIENT_EVIDENCE", "Missing: " + "; ".join(missing)

    available = profile.available_hours * cfg.effort_slack
    if g.est_effort_hours > available:
        gates["feasibility"] = "fail"
        gap = g.est_effort_hours - available
        return gates, "NO-GO", (
            f"Too big for this student: needs ~{g.est_effort_hours:.0f} h, "
            f"available {available:.0f} h (gap {gap:.0f} h)"
        )

    if g.risk_blocker:
        gates["risk"] = "fail"
        return gates, "NO-GO", f"Risk blocker: {g.risk_blocker}"

    if g.duplicate_product and scores["differentiation"] < 3:
        gates["duplicate"] = "fail"
        return gates, "NO-GO", f"Duplicate of existing product: {g.duplicate_product}"

    return gates, None, None


# ---------------------------------------------------------------- core
def _core(scores: dict[str, float], weights: dict[str, float], cfg: EngineConfig) -> tuple[float, str]:
    s = weighted_score(scores, weights)
    return s, classify(s, scores, cfg)


def sensitivity(scores: dict[str, float], confs: dict[str, float], weights: dict[str, float],
                cfg: EngineConfig, base_verdict: str) -> dict:
    runs, flips = 0, []
    for d in DIMENSIONS:
        for factor in (1 - cfg.sensitivity_weight_pct, 1 + cfg.sensitivity_weight_pct):
            w2 = shift_weight(weights, d, factor)
            s2, v2 = _core(scores, w2, cfg)
            runs += 1
            if v2 != base_verdict:
                flips.append({"change": f"weight {d} x{factor:.2f}", "score": round(s2, 2), "verdict": v2})
    least = min(DIMENSIONS, key=lambda d: (confs[d], DIMENSIONS.index(d)))
    for delta in (-cfg.sensitivity_score_delta, cfg.sensitivity_score_delta):
        sc2 = dict(scores)
        sc2[least] = max(0.0, min(5.0, sc2[least] + delta))
        s2, v2 = _core(sc2, weights, cfg)
        runs += 1
        if v2 != base_verdict:
            flips.append({"change": f"{least} {delta:+.1f}", "score": round(s2, 2), "verdict": v2})
    return {"runs": runs, "flipped": len(flips), "flips": flips}


def what_would_make_go(scores: dict[str, float], confs: dict[str, float], weights: dict[str, float],
                       cfg: EngineConfig, top_n: int = 3) -> list[WhatIfChange]:
    """Smallest single-dimension raise that gives a STABLE GO."""
    candidates: list[tuple[float, float, WhatIfChange]] = []
    for d in DIMENSIONS:
        step = 0.5
        new_val = scores[d]
        while new_val + step <= 5.0 + 1e-9:
            new_val = round(new_val + step, 2)
            sc2 = dict(scores)
            sc2[d] = new_val
            s2, v2 = _core(sc2, weights, cfg)
            if v2 == "GO":
                sens = sensitivity(sc2, confs, weights, cfg, "GO")
                if sens["flipped"] == 0:
                    delta = new_val - scores[d]
                    candidates.append((delta, -s2, WhatIfChange(
                        dimension=d, from_score=scores[d], to_score=new_val,
                        change=f"Raise {d} from {scores[d]} to {new_val}",
                        new_score=round(s2, 2), new_verdict="GO")))
                    break
    candidates.sort(key=lambda c: (c[0], c[1], DIMENSIONS.index(c[2].dimension)))
    return [c[2] for c in candidates[:top_n]]


def decide(req: VerdictRequest, cfg: EngineConfig) -> Verdict:
    by_dim: dict[str, DimensionScore] = {s.dimension: s for s in req.scores}
    missing = [d for d in DIMENSIONS if d not in by_dim]
    if missing:
        raise ValueError(f"missing dimension scores: {missing}")
    scores = {d: by_dim[d].score for d in DIMENSIONS}
    confs = {d: by_dim[d].confidence for d in DIMENSIONS}
    weights = weights_for(req.profile, cfg)
    base: dict[str, Any] = dict(
        idea_id=req.idea_id, version=req.version, run_id=req.run_id,
        weights=weights,
        thresholds={"T_go": cfg.t_go, "T_no": cfg.t_no, "floor": cfg.floor},
        scores=[by_dim[d] for d in DIMENSIONS],
        versions={"engine": cfg.engine_version, "rubrics": req.rubrics_version,
                  "profile_weights": cfg.weights_version},
    )

    # Scorers that abstained (no evidence) -> cannot decide
    abstained = [d for d in DIMENSIONS if by_dim[d].abstained]
    gates, failed, reason = check_gates(req.gates, req.profile, scores, cfg)
    conf = overall_confidence(confs, req.gates.n_sources)

    if failed:
        return Verdict(**base, verdict=cast(VerdictLabel, failed), stability="STABLE", score=None,
                       confidence=conf, gates=gates, reason=reason,
                       weakest_dimension=None, what_would_make_go=[],
                       sensitivity={"runs": 0, "flipped": 0, "flips": []})

    score = weighted_score(scores, weights)
    if abstained or conf < cfg.min_confidence:
        why = (f"Scorers abstained (no evidence): {', '.join(abstained)}" if abstained
               else f"Confidence {conf:.2f} below {cfg.min_confidence}")
        return Verdict(**base, verdict="INSUFFICIENT_EVIDENCE", stability="STABLE",
                       score=score, confidence=conf, gates=gates, reason=why,
                       weakest_dimension=None, what_would_make_go=[],
                       sensitivity={"runs": 0, "flipped": 0, "flips": []})

    verdict = classify(score, scores, cfg)
    sens = sensitivity(scores, confs, weights, cfg, verdict)
    stability: Stability = "BORDERLINE" if sens["flipped"] else "STABLE"
    wmg = [] if (verdict == "GO" and stability == "STABLE") else what_would_make_go(scores, confs, weights, cfg)
    weak = weakest(scores, weights)
    reason = {
        "GO": "Score above T_go and no dimension below the floor",
        "PIVOT": f"Score between T_no and T_go or floor breach; weakest: {weak}",
        "NO-GO": "Score below T_no",
    }[verdict]
    return Verdict(**base, verdict=cast(VerdictLabel, verdict), stability=stability, score=round(score, 2),
                   confidence=conf, gates=gates, reason=reason, weakest_dimension=weak,
                   what_would_make_go=wmg, sensitivity=sens)


def apply_whatif(req: VerdictRequest, dimension: str, new_score: float, cfg: EngineConfig) -> Verdict:
    """Apply a change and return version+1 computed by the engine."""
    new_scores = [
        s.model_copy(update={"score": new_score}) if s.dimension == dimension else s
        for s in req.scores
    ]
    req2 = req.model_copy(update={"scores": new_scores, "version": req.version + 1})
    return decide(req2, cfg)


def apply_objections(scores: list[DimensionScore], accepted: dict[str, int]) -> list[DimensionScore]:
    """Challenge rule: each accepted objection -0.5 score (max -1.0) and -0.1 confidence."""
    out = []
    for s in scores:
        n = accepted.get(s.dimension, 0)
        if n:
            out.append(s.model_copy(update={
                "score": max(0.0, s.score - min(1.0, 0.5 * n)),
                "confidence": max(0.0, round(s.confidence - 0.1 * n, 4)),
            }))
        else:
            out.append(s)
    return out
