"""Run budgets (tokens, pages, steps, cost). Going over pauses the run and asks the user to approve."""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field


@dataclass
class Budget:
    max_tokens: int = int(os.getenv("BUDGET_MAX_TOKENS", "50000"))
    max_pages: int = int(os.getenv("BUDGET_MAX_PAGES", "30"))
    max_steps: int = int(os.getenv("BUDGET_MAX_STEPS", "40"))
    max_cost_usd: float = float(os.getenv("BUDGET_MAX_COST_USD", "0.05"))
    spent: dict = field(default_factory=lambda: {"tokens": 0, "pages": 0, "steps": 0, "cost_usd": 0.0})

    def record(self, tokens: int = 0, pages: int = 0, steps: int = 0, cost_usd: float = 0.0) -> None:
        self.spent["tokens"] += int(tokens)
        self.spent["pages"] += int(pages)
        self.spent["steps"] += int(steps)
        self.spent["cost_usd"] = round(self.spent["cost_usd"] + float(cost_usd), 6)

    def would_exceed(self, tokens: int = 0, pages: int = 0, steps: int = 1, cost_usd: float = 0.0) -> str | None:
        s = self.spent
        if s["tokens"] + tokens > self.max_tokens:
            return f"tokens {s['tokens'] + tokens} > {self.max_tokens}"
        if s["pages"] + pages > self.max_pages:
            return f"pages {s['pages'] + pages} > {self.max_pages}"
        if s["steps"] + steps > self.max_steps:
            return f"steps {s['steps'] + steps} > {self.max_steps}"
        if s["cost_usd"] + cost_usd > self.max_cost_usd:
            return f"cost ${s['cost_usd'] + cost_usd:.4f} > ${self.max_cost_usd}"
        return None

    def approve(self, factor: float = 2.0) -> None:
        self.max_tokens = int(self.max_tokens * factor)
        self.max_pages = int(self.max_pages * factor)
        self.max_steps = int(self.max_steps * factor)
        self.max_cost_usd = round(self.max_cost_usd * factor, 4)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Budget":
        return cls(**d)
