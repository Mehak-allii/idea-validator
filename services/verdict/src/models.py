"""Schemas for M11 (Guide Section 2.2 / 2.3)."""
from __future__ import annotations

import json
import os
from typing import Literal, Optional

from pydantic import BaseModel, Field

DIMENSIONS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
Goal = Literal["startup", "portfolio", "course_project"]
VerdictLabel = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
Stability = Literal["STABLE", "BORDERLINE"]


class DimensionScore(BaseModel):
    dimension: Literal["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
    score: float = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str] = []
    features: dict = {}
    reason: str = ""
    rubric_version: str = ""
    model: str = ""

    @property
    def abstained(self) -> bool:
        return len(self.evidence_ids) == 0


class Profile(BaseModel):
    user_id: str = "anon"
    goal: Goal = "portfolio"
    hours_per_week: float = 10
    weeks_available: float = 12
    team_size: int = 1
    skills: list[str] = []
    compute: str = "laptop"

    @property
    def available_hours(self) -> float:
        return self.hours_per_week * self.weeks_available * self.team_size


class GateInput(BaseModel):
    n_sources: int = 0
    n_platforms: int = 0
    est_effort_hours: float = 0
    risk_blocker: Optional[str] = None
    duplicate_product: Optional[str] = None


class VerdictRequest(BaseModel):
    idea_id: str
    version: int = 1
    run_id: str = "run_local"
    rubrics_version: str = "r1"
    profile: Profile
    gates: GateInput
    scores: list[DimensionScore]


class WhatIfRequest(VerdictRequest):
    dimension: str
    new_score: float = Field(ge=0, le=5)


class WhatIfChange(BaseModel):
    dimension: str
    from_score: float
    to_score: float
    change: str
    new_score: float
    new_verdict: str


class Verdict(BaseModel):
    idea_id: str
    version: int
    run_id: str
    verdict: VerdictLabel
    stability: Stability
    score: Optional[float]
    confidence: float
    gates: dict
    reason: Optional[str]
    weights: dict
    thresholds: dict
    scores: list[DimensionScore]
    weakest_dimension: Optional[str]
    what_would_make_go: list[WhatIfChange]
    sensitivity: dict
    versions: dict


DEFAULT_PRESETS: dict[str, dict[str, float]] = {
    "startup":        {"demand_pain": 25, "competition": 20, "differentiation": 20, "feasibility": 15, "risk": 15, "learning": 5},
    "portfolio":      {"demand_pain": 15, "competition": 15, "differentiation": 15, "feasibility": 25, "risk": 10, "learning": 20},
    "course_project": {"demand_pain": 10, "competition": 10, "differentiation": 15, "feasibility": 35, "risk": 10, "learning": 20},
}


class EngineConfig(BaseModel):
    t_go: float = 70
    t_no: float = 50
    floor: float = 1.5
    min_confidence: float = 0.5
    sensitivity_weight_pct: float = 0.20
    sensitivity_score_delta: float = 1.0
    min_sources: int = 3          # evidence gate: independent sources needed
    min_platforms: int = 2        # evidence gate: platforms needed
    effort_slack: float = 1.0     # feasibility gate: allow est. effort up to available hours x slack
    weight_presets: dict[str, dict[str, float]] = DEFAULT_PRESETS
    engine_version: str = "m11@v1"
    weights_version: str = "w1"

    @classmethod
    def load(cls) -> "EngineConfig":
        """Read from the file mounted from the ConfigMap (VERDICT_CONFIG), else defaults."""
        path = os.getenv("VERDICT_CONFIG", "/app/config/verdict.json")
        if os.path.exists(path):
            with open(path) as f:
                return cls(**json.load(f))
        return cls()
