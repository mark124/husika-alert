"""Pledge ledger -- turns the reply into a commitment, and social proof into a real number.

Two behavioural jobs in one loop:

  1. COMMITMENT DEVICE. "Reply YES to pledge you'll de-stock this week" asks for an active
     commitment, not for information. People who commit follow through far more often than
     people who merely receive advice.

  2. HONEST SOCIAL PROOF. Every pledge is a row here, so the "already N families have
     pledged" line in the next alert is COUNTED, never claimed. When a household replies
     YES the count rises and the next message gets truthfully stronger -- a dynamic norm.

We report an absolute count rather than a percentage on purpose: real SMS response rates
in low-connectivity areas are low, so "71% of farmers replied" would not survive contact
with anyone who has run a last-mile service. A growing count is both honest and stronger.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import DATA_DIR

_PATH = DATA_DIR / "pledges.json"


def _load() -> dict:
    return json.loads(_PATH.read_text(encoding="utf-8"))


def _save(d: dict) -> None:
    _PATH.write_text(json.dumps(d, indent=2), encoding="utf-8")


def uptake(district_id: str, audience: str) -> dict | None:
    """Real counted pledges for a district+audience, or None if nothing is tracked."""
    d = _load()
    seed = d.get("seed", {}).get(district_id, {}).get(audience)
    if seed is None:
        return None
    live = sum(1 for r in d.get("log", [])
               if r.get("district") == district_id and r.get("audience") == audience)
    reachable = d.get("reachable", {}).get(district_id, {}).get(audience) or 0
    pledged = seed + live
    return {
        "pledged": pledged,
        "live": live,
        "reachable": reachable,
        "pct": round(100.0 * pledged / reachable, 1) if reachable else None,
        "ward": d.get("ward", {}).get(district_id, {}).get(audience, ""),
        "seed_simulated": bool(d.get("seed_simulated")),
    }


def record(district_id: str, audience: str, household: str = "sms-reply") -> dict:
    """Log one inbound YES pledge. In deployment this is called by the SMS webhook."""
    d = _load()
    d.setdefault("log", []).append(
        {"district": district_id, "audience": audience, "household": household}
    )
    _save(d)
    return uptake(district_id, audience)


def reset_live() -> None:
    """Clear live pledges (keeps the simulated seed). Used to reset a demo."""
    d = _load()
    d["log"] = []
    _save(d)
