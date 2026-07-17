"""Faithfulness check -- proves an alert cannot fabricate.

An early-warning message that invents a number, a date, or a disaster is worse than no
message at all: it burns the trust the whole system runs on. So we don't just ask the
model nicely -- we audit the output.

Every generated alert is checked against its fact sheet:

  1. NUMBERS      every digit-string in the message must exist in the fact sheet
                  (catches invented statistics, casualty counts, dates, and percentages)
  2. KEYWORD      the reply keyword must survive verbatim -- an SMS gateway matches it
                  literally, so a "helpful" rewording silently breaks the pledge loop
  3. MEMORY       the remembered disaster's name must survive exactly -- it IS the nudge
  4. COUNT        the neighbour count must survive exactly (social proof must stay true)
  5. HAZARD       the message must not drift to a hazard the data doesn't show
  6. LENGTH       must still fit SMS

Run:  python -m husika.faithful          (audits every audience x language)
"""
from __future__ import annotations

import re
import sys

SMS_LIMIT = 480          # ~3 SMS segments
_NUM = re.compile(r"\d+(?:[.,]\d+)?")

# Hazard words that would indicate drift, per hazard actually detected.
_HAZARD_WORDS = {
    "drought": ["flood", "mafuriko", "floods", "flooding"],
    "flood": ["drought", "ukame"],
}


def _numbers_in(text: str) -> set[str]:
    return {m.group(0).replace(",", ".").rstrip(".0").rstrip(".") or "0"
            for m in _NUM.finditer(text)}


def _allowed_numbers(fact_sheet: dict) -> set[str]:
    """Every number the fact sheet contains, in any nested value."""
    out: set[str] = set()

    def walk(v) -> None:
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, bool) or v is None:
            return
        elif isinstance(v, (int, float)):
            out.update(_numbers_in(str(abs(v))))
        elif isinstance(v, str):
            out.update(_numbers_in(v))

    walk(fact_sheet)
    return out


def check(body: str, fact_sheet: dict) -> dict:
    """Audit one generated alert against the facts it was allowed to use."""
    violations: list[str] = []

    # 1. no invented numbers
    allowed = _allowed_numbers(fact_sheet)
    for n in _numbers_in(body):
        if n not in allowed:
            violations.append(f"invented number '{n}' (not in the fact sheet)")

    # 2. reply keyword survives verbatim (the SMS gateway matches on it literally)
    kw = (fact_sheet.get("action") or {}).get("reply_keyword_exact")
    if kw and kw not in body:
        violations.append(f"reply keyword '{kw}' was dropped or reworded")

    # 3. the remembered disaster's name survives -- it is the nudge
    name = (fact_sheet.get("remembered_disaster") or {}).get("name")
    if name and name not in body:
        violations.append(f"remembered disaster '{name}' was dropped")

    # 4. the neighbour count survives exactly
    np = fact_sheet.get("neighbours_pledged") or {}
    if np.get("count") is not None and str(np["count"]) not in body:
        violations.append(f"neighbour count '{np['count']}' was dropped or changed")

    # 5. no hazard drift
    hazard = fact_sheet.get("hazard")
    for w in _HAZARD_WORDS.get(hazard, []):
        if re.search(rf"\b{re.escape(w)}\b", body, re.I):
            violations.append(f"hazard drift: message mentions '{w}' but the data shows {hazard}")

    # 6. still an SMS
    if len(body) > SMS_LIMIT:
        violations.append(f"too long for SMS: {len(body)} chars (limit {SMS_LIMIT})")

    return {"ok": not violations, "violations": violations, "chars": len(body)}


# --------------------------------------------------------------------------
# audit: run the whole matrix and report an honest pass rate
# --------------------------------------------------------------------------
def audit(district_id: str = "KE-TUR", polish: bool = False) -> int:
    from .detector import detect, load_district
    from .analog import most_similar
    from .nudge import compose, fact_sheet, _messenger, _action, _point
    from . import pledges

    d = load_district(district_id)
    risk = detect(d)
    analog = most_similar(risk)

    plan = [("farmer", "sw"), ("farmer", "en"),
            ("pastoralist", "sw"), ("pastoralist", "en"),
            ("health_worker", "en"), ("health_worker", "sw")]

    print(f"Faithfulness audit -- {district_id} | polish={'LLM' if polish else 'template'}")
    print("=" * 72)
    passed = 0
    for audience, lang in plan:
        a = compose(risk, analog, audience, language=lang, channel="sms", polish=polish)
        fs = fact_sheet(risk, analog, audience, lang, _messenger(district_id, audience),
                        _action(risk.hazard, audience),
                        _point(district_id, (_action(risk.hazard, audience) or {}).get("point")),
                        pledges.uptake(district_id, audience))
        r = check(a.body, fs)
        passed += r["ok"]
        mark = "PASS" if r["ok"] else "FAIL"
        print(f"  [{mark}] {audience:14s} {lang}  {r['chars']:3d} chars")
        for v in r["violations"]:
            print(f"         - {v}")
    total = len(plan)
    print("-" * 72)
    print(f"  {passed}/{total} alerts fully grounded "
          f"({'no invented facts' if passed == total else 'SEE FAILURES ABOVE'})")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(audit(polish="--polish" in sys.argv))
