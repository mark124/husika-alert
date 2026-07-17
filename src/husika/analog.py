"""Historical-analog lookup: 'this looks like <the disaster you remember>'.

Powers the strongest behavioral lever -- availability heuristic + loss aversion.
The key insight from field research: communities across the IGAD region *name*
their disasters (Turkana's 'Lopiar', Somali 'Sima', Karamojong 'Akoro'), and a
named event triggers memory far more than a bare year. So the matcher prefers,
in order: same hazard family -> the community's own remembered events -> a real
local NAME -> matching severity -> recency. We never cite an invented event.
"""
from __future__ import annotations

import json

from . import DATA_DIR
from .models import Analog, RiskEvent

_SEV = {"watch": 1, "alert": 2, "emergency": 3}
_CONF = {"high": 0.5, "medium": 0.25, "low": 0.0}
_HAZARD_FAMILY = {
    "drought": {"drought", "famine"},   # famine is the feared escalation of drought
    "flood": {"flood", "landslide"},    # both are heavy-rain driven
}


def _catalogue() -> list[dict]:
    data = json.loads((DATA_DIR / "event_catalogue.json").read_text(encoding="utf-8"))
    return data["events"]


_MAX_SCORE = 9.5   # for normalizing to a readable 0..1 similarity


def _score(event: dict, risk: RiskEvent) -> float:
    family = _HAZARD_FAMILY.get(risk.hazard, {risk.hazard})
    if event["hazard"] not in family:
        return 0.0

    ev_regions = set(t.lower() for t in event.get("regions", []))
    ev_comms = set(t.lower() for t in event.get("communities", []))
    # Local region is the strongest signal; an ethnic-community tag (e.g. "somali")
    # spans borders, so it counts for less and same-country is required to lean on it.
    region_overlap = 1.0 if set(risk.region_tags) & ev_regions else 0.0
    community_overlap = 1.0 if set(risk.communities) & ev_comms else 0.0
    country_match = 1.0 if event.get("country", "").lower() == risk.country.lower() else 0.0

    named = 1.0 if event.get("local_name") else 0.0

    sev_risk = _SEV.get(risk.severity, 2)
    sev_ev = _SEV.get(event.get("severity_tier", "alert"), 2)
    severity_close = 1.0 - abs(sev_risk - sev_ev) / 2.0        # 1.0 same, 0.5 adjacent

    recency = max(0.0, min(1.0, (event.get("year", 1980) - 1900) / 130.0))
    conf = _CONF.get(event.get("confidence", "medium"), 0.25)

    return (
        3.0 * region_overlap        # cite the disaster from THIS place first
        + 1.0 * community_overlap    # then the one this people named (cross-border, weaker)
        + 1.0 * country_match
        + 1.5 * named                # a named event is more memorable
        + 1.5 * severity_close
        + 1.0 * recency
        + conf
    )


def most_similar(risk: RiskEvent) -> Analog | None:
    best, best_score = None, 0.0
    for ev in _catalogue():
        s = _score(ev, risk)
        if s > best_score:
            best, best_score = ev, s
    if best is None:
        return None
    # normalize score to a readable 0..1 similarity
    similarity = round(min(1.0, best_score / _MAX_SCORE), 3)
    return Analog(
        event_id=best["event_id"],
        year=best.get("year", 0),
        year_label=best.get("year_label", ""),
        local_name=best.get("local_name", ""),
        name_meaning=best.get("name_meaning", ""),
        impact_short=best["impact_short"],
        similarity=similarity,
        source=best.get("source_url", best.get("source", "")),
        is_named=bool(best.get("local_name")),
    )
