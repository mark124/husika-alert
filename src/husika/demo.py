"""End-to-end demo: raw ICPAC forecast -> detected risk -> behavioral alerts.

Run:  python -m husika.demo            (from the src/ directory)
   or python src/husika/demo.py       (from the project root)
"""
from __future__ import annotations

import sys
from pathlib import Path

# allow running as a plain script from the project root
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from husika.detector import detect, load_district
from husika.analog import most_similar
from husika.nudge import compose

LINE = "=" * 74


def _hr(title: str) -> None:
    print(f"\n{LINE}\n {title}\n{LINE}")


def run(district_id: str = "KE-TUR") -> None:
    district = load_district(district_id)
    fc = district["forecast"]

    _hr("BEFORE  -  the warning as it exists today (raw ICPAC science)")
    print(
        f"  {district['name']}, {district['country']} | {fc['season']}\n"
        f"  \"SPI-6 = {fc.get('spi6')}, SPI-3 = {fc.get('spi3')}, SPI-12 = {fc.get('spi12')}.\"\n"
        f"  source: {district['observed']['source']}\n"
        f"  -> Technically correct, and REAL. A farmer or herder still cannot act on it."
    )

    risk = detect(district)
    analog = most_similar(risk)

    _hr("DETECTED RISK  (grounded, human-readable)")
    print(f"  hazard   : {risk.hazard.upper()}   severity: {risk.severity.upper()}")
    for r in risk.rationale:
        print(f"  - {r}")
    if analog:
        named = f'"{analog.local_name}" ({analog.name_meaning})' if analog.local_name else analog.year_label
        print(
            f"  analog   : the disaster this community remembers -> {named}\n"
            f"             similarity {analog.similarity} -- {analog.impact_short}"
        )

    _hr("AFTER  -  the same warning, rebuilt to drive ACTION")
    plan = [
        ("farmer", "sw", "sms"),
        ("pastoralist", "sw", "sms"),
        ("health_worker", "en", "whatsapp"),
        ("officer", "en", "whatsapp"),
    ]
    for audience, lang, channel in plan:
        alert = compose(risk, analog, audience, language=lang, channel=channel)
        print(f"\n  >> {audience.upper():14s} [{lang}] via {channel}  (from {alert.messenger})")
        print(f"     {alert.body}")
        used = ", ".join(sorted(alert.levers.keys())) or "none"
        print(f"     nudges: {used}")

    _hr("Every motivating claim traces to real source data (no invented hazards)")
    print(
        "  memory  -> historical event catalogue (real past events)\n"
        "  social  -> community uptake table (SIMULATED, clearly labeled)\n"
        "  faith   -> registered local messenger\n"
        "  action  -> one feasible step per audience (EAST-Easy)\n"
    )


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "KE-TUR")
