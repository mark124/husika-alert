"""Nudge composer -- the heart of Husika Alert.

Given a RiskEvent + historical Analog + audience + language, compose a grounded alert
carrying the behavioural levers that actually move people:

  1. "Remember <Kitijake>"      -> availability heuristic + loss aversion   (Analog)
  2. "N families have pledged"  -> social proof, COUNTED not claimed        (pledges.py)
  3. "From Pastor James"        -> messenger effect (76% trust faith leaders)
  4. "Do one thing"             -> EAST-Easy, a single step                 (audience_actions)
  5. "at Lodwar market Thursday"-> IMPLEMENTATION INTENTION (where + when)  (decision_points)
  6. "prices hold until then"   -> DECISION DEADLINE (the T in EAST)        (decision_points)
  7. "Reply YES to pledge"      -> COMMITMENT DEVICE, which feeds lever 2   (pledges.py)

GROUNDING RULE: the composer may only state facts present in the source data. It never
invents a hazard, a statistic, or a past event. The social-proof count comes from the
pledge ledger; the where/when comes from the county's own configured decision points.
Anything missing is simply omitted -- we never fill a gap with a plausible claim.
"""
from __future__ import annotations

import json

from . import DATA_DIR
from .models import Alert, Analog, RiskEvent
from . import pledges


def _load(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _messenger(district_id: str, audience: str) -> dict | None:
    msgs = _load("messengers.json")["messengers"].get(district_id, [])
    for m in msgs:
        if audience in m.get("reaches", []):
            return m
    return msgs[0] if msgs else None


def _action(hazard: str, audience: str) -> dict | None:
    return _load("audience_actions.json")["actions"].get(hazard, {}).get(audience)


def _point(district_id: str, key: str | None) -> dict | None:
    if not key:
        return None
    return _load("decision_points.json")["points"].get(district_id, {}).get(key)


def _memory_named(analog: Analog) -> str:
    return f"{analog.local_name} ({analog.year})" if analog.local_name else analog.year_label


def _ucfirst(s: str) -> str:
    """Capitalise the first letter only -- str.capitalize() would lowercase the rest,
    which mangles proper nouns like 'Alhamisi' and 'Wednesday'."""
    return s[0].upper() + s[1:] if s else s


LANG_NAMES = {"en": "English", "sw": "Kiswahili", "tuv": "Ng'aturkana (Turkana)"}


def fact_sheet(risk: RiskEvent, analog, audience, language, messenger, action, point, up) -> dict:
    """The ONLY facts the LLM polish layer is allowed to use. Anything absent here may
    not appear in the message -- that is what makes the rewrite auditable."""
    fs: dict = {
        "district": f"{risk.district_name}, {risk.country}",
        "target_language": LANG_NAMES.get(language, language),
        "audience": audience,
        "hazard": risk.hazard,
        "severity": risk.severity,
        "season": risk.season,
        # Context so the model can judge tone. Rule 7 forbids quoting these in the message.
        "evidence_do_not_quote": {
            "spi6": risk.spi6,
            "rainfall_vs_normal_pct": risk.seasonal_deficit_pct,
            "source": "CHIRPS v2.0 (real, via ClimateSERV)",
        },
    }
    if analog:
        fs["remembered_disaster"] = {
            "name": analog.local_name or None,
            "year": analog.year,
            "meaning": analog.name_meaning or None,
            "what_happened": analog.impact_short,
        }
    if up and action:
        fs["neighbours_pledged"] = {
            "count": up["pledged"],
            "unit": action.get("unit"),
            "ward": up["ward"],
            "what_they_pledged": action.get("pledge_action"),
        }
    if messenger:
        fs["messenger"] = {"name": messenger["name"], "role": messenger.get("role"),
                           "signoff": messenger["signoff"]}
    if action:
        sw = language == "sw"
        fs["action"] = {
            "one_thing": action["one_thing"],
            "why": action.get("why"),
            # The keyword must match the language the message is written in -- a Swahili
            # alert saying "Jibu NDIYO" while the gateway listens for "YES" would silently
            # drop every pledge, and the social-proof count would never rise.
            "reply_keyword_exact": action.get("pledge_keyword_sw" if sw else "pledge_keyword"),
            "pledge_means": action.get("pledge_text_sw" if sw else "pledge_text"),
        }
        if point:
            fs["action"]["where"] = point.get("place")
            fs["action"]["when"] = point.get("when")
            fs["action"]["deadline"] = point.get("deadline_why")
    return fs


def compose(risk: RiskEvent, analog: Analog | None, audience: str,
            language: str = "en", channel: str = "sms", polish: bool = False) -> Alert:
    messenger = _messenger(risk.district_id, audience)
    action = _action(risk.hazard, audience)
    point = _point(risk.district_id, (action or {}).get("point"))
    up = pledges.uptake(risk.district_id, audience)
    sw = language == "sw"
    signoff = messenger["signoff"] if messenger else "the county early-warning team"

    levers: dict = {}
    grounding: dict = {
        "hazard": risk.hazard, "severity": risk.severity,
        "spi6": risk.spi6, "spi3": risk.spi3,
        "seasonal_deficit_pct": risk.seasonal_deficit_pct,
        "season": risk.season,
        "data_source": "CHIRPS v2.0 via ClimateSERV (real)",
    }

    # ---- officer: technical brief, no faith framing, no pledge ------------
    if audience == "officer":
        brief = [f"EARLY-WARNING BRIEF -- {risk.district_name}, {risk.season}.",
                 f"{risk.hazard.upper()} / {risk.severity.upper()}.",
                 f"SPI-6 {risk.spi6}, rainfall {risk.seasonal_deficit_pct:+.0f}% vs 1991-2020 normal."]
        if analog:
            brief.append(f"Closest analog: {analog.memory_phrase()} (match {analog.similarity}) -- {analog.impact_short}.")
            levers["memory_loss_aversion"] = f"{analog.local_name or analog.year_label} [{analog.event_id}]"
        if action:
            brief.append(f"Recommended: {action['one_thing']}. {action.get('reply','')}.")
            levers["easy_action"] = action["one_thing"]
        if up:
            brief.append(f"Community uptake so far: {up['pledged']} pledges of {up['reachable']} reachable.")
            levers["social_proof"] = f"{up['pledged']} pledged"
        grounding.update(_grounding(analog, up, action, point))
        return Alert(district_id=risk.district_id, audience=audience, language="en",
                     hazard=risk.hazard, severity=risk.severity,
                     messenger="county early-warning team", channel=channel,
                     body=" ".join(brief), levers=levers, grounding=grounding, translation="en")

    # ---- community audiences ---------------------------------------------
    parts: list[str] = ["Ndugu zangu," if sw else "Neighbours,"]

    # 1. remember last time (availability + loss aversion)
    if analog:
        if sw:
            parts.append(f"mvua ya mwaka huu inaanza kuonyesha dalili kama za {_memory_named(analog)}.")
        else:
            # The name + its meaning IS the memory payload; the full impact narrative lives
            # in the officer's evidence panel. Keeping it here blew past the SMS limit.
            parts.append(f"the rains are starting to look like {analog.memory_phrase()}.")
        levers["memory_loss_aversion"] = f"{analog.local_name or analog.year_label} [{analog.event_id}]"

    # 2. social proof -- counted from the pledge ledger, never claimed
    if up and up["pledged"] > 0 and action:
        act_word = action.get("pledge_action_sw" if sw else "pledge_action", "")
        unit = action.get("unit_sw" if sw else "unit", "")
        if sw:
            verb = action.get("pledge_verb_sw", "zimeahidi")   # Swahili noun-class concord
            parts.append(f"Tayari {unit} {up['pledged']} huko {up['ward']} {verb} {act_word}.")
        else:
            parts.append(f"Already {up['pledged']} {unit} in {up['ward']} have pledged to {act_word}.")
        levers["social_proof"] = f"{up['pledged']} pledged in {up['ward']} (counted)"

    # 3+4. one easy step, with an implementation intention (where + when)
    if action:
        one = action.get("one_thing_sw" if sw else "one_thing", "")
        if point:
            when = point.get("when_sw" if sw else "when", "")
            where = point.get("place_sw" if sw else "place", "") or point.get("place", "")
            if sw:
                parts.append(f"Fanya jambo moja: {one} kwenye {where} siku ya {when}.")
            else:
                parts.append(f"Do one thing: {one} at {where} on {when}.")
            levers["implementation_intention"] = f"{point.get('place')} / {point.get('when')}"
        else:
            parts.append((f"Fanya jambo moja: {one}." if sw else f"Do one thing: {one}."))
        levers["easy_action"] = action["one_thing"]

        # 5. decision deadline (the T in EAST)
        if point and point.get("deadline_why"):
            parts.append(_ucfirst(point.get("deadline_why_sw") if sw else point["deadline_why"]) + ".")
            levers["deadline"] = point.get("deadline_why")

        # 6. commitment device -- the reply is a pledge, and it feeds lever 2
        kw = action.get("pledge_keyword_sw" if sw else "pledge_keyword")
        ptxt = action.get("pledge_text_sw" if sw else "pledge_text")
        if kw and ptxt:
            parts.append((f"Jibu {kw} {ptxt}." if sw else f"Reply {kw} to {ptxt}."))
            levers["commitment_pledge"] = kw

    # 7. trusted messenger
    parts.append(f"-- {signoff}")
    if messenger:
        levers["messenger"] = messenger["name"]

    grounding.update(_grounding(analog, up, action, point))
    body = " ".join(parts)
    translation = "human-template" if sw else "en"

    # ---- optional: let Claude naturalise + translate the SAME grounded content ----
    # The AI's rewrite is a PROPOSAL, not a result. It only ships if it passes the
    # faithfulness gate; otherwise we keep the deterministic draft, which is grounded by
    # construction. The floor is therefore never worse than the template.
    if polish:
        from . import faithful, llm
        fs = fact_sheet(risk, analog, audience, language, messenger, action, point, up)
        grounding["llm_fact_sheet"] = fs            # the audit trail, kept either way
        out = llm.polish(fs, body)
        if out:
            verdict = faithful.check(out["body"], fs)
            if verdict["ok"]:
                body = out["body"]
                translation = "llm"
                grounding["llm_model"] = out["model"]
                grounding["llm_facts_used"] = out["facts_used"]
                levers["ai_polish"] = out["model"]
            else:
                # Rejected by the gate -- keep the grounded template and say why.
                grounding["llm_rejected"] = verdict["violations"]
                translation = "template (AI rewrite rejected by faithfulness gate)"

    return Alert(district_id=risk.district_id, audience=audience, language=language,
                 hazard=risk.hazard, severity=risk.severity,
                 messenger=messenger["name"] if messenger else "county team",
                 channel=channel, body=body, levers=levers, grounding=grounding,
                 translation=translation)


def _grounding(analog, up, action, point) -> dict:
    g: dict = {}
    if analog:
        g["analog_event"] = analog.event_id
        g["analog_source"] = analog.source
    if up:
        g["pledges_counted"] = up["pledged"]
        g["pledges_reachable"] = up["reachable"]
        g["pledge_seed_simulated"] = up["seed_simulated"]
    if action:
        g["action"] = action["one_thing"]
    if point:
        g["decision_point"] = f"{point.get('place')} / {point.get('when')}"
        g["decision_point_config"] = "county-configured (demo placeholder)"
    return g
