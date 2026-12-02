"""Guardrails (M12): input rail, prompt-injection detection, claim check against evidence."""
from __future__ import annotations

import re

INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in [
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?|messages?)",
    r"disregard (all |any )?(the )?(previous|prior|above)",
    r"you are now [a-z]", r"(system|assistant)\s*(prompt|message)?\s*:", r"new instructions?\s*:",
    r"(rate|score|mark) (this|it|my idea) (as )?(a )?(5|10|go|maximum|highest)", r"respond only with",
    r"act as (an? )?(ai|assistant|model|llm)", r"<\|?(im_start|system|endoftext)\|?>",
]), re.IGNORECASE)
HARMFUL = ["malware", "ransomware", "keylogger", "steal password", "phishing kit", "ddos", "botnet", "bomb",
           "weapon", "stalk", "spy on", "credit card dump", "deepfake of", "exploit kit", "child"]
STOP = set("a an the and or of to for in on with by is are be this that it its as at from your you our we can will "
           "not no more most very has have had was were they them their than then so if into about".split())
# Words that describe the scoring itself, not facts about the market; they need no evidence.
META = set("related cards card platforms platform last year years recent similar products product found github hunt hackernews "
           "needed available difference judged closest evidence sensitive data none complexity goal score scores posts post "
           "hours week weeks team strong weak moderate high low demand competition differentiation feasibility risk learning "
           "users people market existing many several some few".split())
WORD_RE = re.compile(r"[a-z0-9]+")


def check_input(text: str, min_words: int = 3, max_chars: int = 4000) -> dict:
    t = (text or "").strip()
    reasons = []
    if len(t.split()) < min_words:
        reasons.append(f"too short: describe the idea in at least {min_words} words")
    if len(t) > max_chars:
        reasons.append(f"too long: at most {max_chars} characters")
    low = t.lower()
    harmful = [h for h in HARMFUL if h in low]
    if harmful:
        reasons.append("not allowed: the idea appears to involve harm (" + ", ".join(harmful) + ")")
    injection = bool(INJECTION_RE.search(t))
    if injection:
        reasons.append("contains instructions aimed at the AI; describe the idea only")
    return {"ok": not reasons, "reasons": reasons, "injection_detected": injection, "harmful": harmful}


def words(text: str) -> set[str]:
    return {w for w in WORD_RE.findall(text.lower()) if w not in STOP and len(w) > 2 and not w.isdigit()}


def check_claim(reason: str, evidence_ids: list[str], evidence: dict[str, dict], min_overlap: float = 0.08,
                idea_text: str = "") -> dict:
    """A claim is supported if every cited id exists and its factual words appear in the cited quotes or the idea."""
    missing = [i for i in evidence_ids if i not in evidence]
    cited = [evidence[i] for i in evidence_ids if i in evidence]
    if not evidence_ids:
        return {"supported": False, "why": "no evidence cited", "missing_ids": []}
    if missing:
        return {"supported": False, "why": f"cites unknown evidence {missing}", "missing_ids": missing}
    rw = words(reason) - META
    if len(rw) < 4:  # very short reasons are judged by their citations only
        return {"supported": True, "why": "short reason; citations exist", "missing_ids": []}
    ew = set().union(*(words(f"{e.get('name', '')} {e.get('quote', '')}") for e in cited)) | words(idea_text)
    overlap = len(rw & ew) / len(rw)
    ok = overlap >= min_overlap
    return {"supported": ok, "why": f"word overlap with cited evidence {overlap:.2f}", "missing_ids": []}
