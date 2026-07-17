"""LLM polish -- Claude naturalises and translates the SAME grounded content.

Why this layer exists: the deterministic composer (husika.nudge) assembles a correct,
fully-grounded alert, but it reads like a template because it is one. This layer asks
Claude to rewrite that exact content so it sounds like a person wrote it, and to
translate it properly into the community's language.

THE HARD RULE: Claude may only restate facts from the fact sheet. It may not add a
hazard, a number, a date, a place, a person, or an event. That rule is enforced three
times over:
  1. in the system prompt,
  2. by a strict output schema that makes the model declare which facts it used,
  3. by husika.faithful, which checks the returned text against the fact sheet.

If no API credentials are configured, `polish()` returns None and the caller keeps the
deterministic draft. The product therefore always works offline -- which is the posture
ICPAC says last-mile early warning actually needs.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

MODEL = "claude-opus-4-8"

SYSTEM = """You rewrite early-warning alerts for East African communities so they sound \
like a trusted local person wrote them, not like a template.

You will be given a FACT SHEET and a DRAFT. The draft is already correct and already \
carries the right persuasion levers. Your only job is to make it read naturally in the \
target language, and to translate it faithfully.

ABSOLUTE RULES -- these are not style guidance, they are safety rules. This message goes \
to people who may act on it with their livelihoods:
1. Use ONLY facts that appear in the fact sheet. If it is not in the fact sheet, it does \
not go in the message.
2. NEVER invent or adjust: a hazard, a number, a percentage, a date, a day of the week, \
a place, a person's name, or a past event. Do not round or "improve" any figure.
3. NEVER add urgency the data does not support. Do not upgrade a moderate signal into a \
catastrophe.
4. Keep EVERY lever the draft carries, because each one is doing a job:
   - the named past disaster (this is the community's own memory -- keep the name exactly)
   - the neighbour count (a real counted figure -- keep the number exactly)
   - the one action, with its specific place and day
   - the deadline
   - the reply keyword (keep it EXACTLY -- an SMS gateway matches on it literally)
   - the messenger sign-off
5. Keep it short enough for SMS: aim for under 480 characters.
6. Write in the target language named in the fact sheet. If it is Kiswahili, use natural \
Kiswahili with correct noun-class agreement -- not a word-for-word gloss of the English.
7. Plain, warm, direct. Speak to one person. No jargon, no SPI, no percentages-of-normal, \
no "the model predicts". A herder should understand it instantly.

Return the rewritten message and list every fact you used."""

SCHEMA = {
    "type": "object",
    "properties": {
        "body": {
            "type": "string",
            "description": "The rewritten alert, in the target language, ready to send.",
        },
        "facts_used": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Each fact-sheet fact you used, as a short key (e.g. 'remembered_disaster.name').",
        },
        "added_nothing": {
            "type": "boolean",
            "description": "True only if every claim in your message traces to the fact sheet.",
        },
    },
    "required": ["body", "facts_used", "added_nothing"],
    "additionalProperties": False,
}


def available() -> bool:
    """True if any Anthropic credential is configured (env var or a CLI profile)."""
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    cfg = os.environ.get("ANTHROPIC_CONFIG_DIR")
    base = Path(cfg) if cfg else Path.home() / ".config" / "anthropic"
    return (base / "credentials").exists()


def _call(client, prompt: str, system: str) -> dict:
    kwargs = dict(
        model=MODEL,
        max_tokens=4000,                       # an SMS is short; this is ample headroom
        system=system,
        thinking={"type": "adaptive"},         # Opus 4.8: adaptive is the only on-mode
        messages=[{"role": "user", "content": prompt}],
    )
    try:
        resp = client.messages.create(
            **kwargs,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        )
    except TypeError:
        # Older SDK without output_config: ask for JSON in-prompt instead.
        resp = client.messages.create(
            **{**kwargs, "system": system + "\n\nReturn ONLY a JSON object matching: "
                                           '{"body": str, "facts_used": [str], "added_nothing": bool}'},
        )
    text = next((b.text for b in resp.content if b.type == "text"), "")
    return json.loads(text)


def polish(fact_sheet: dict, draft: str, max_chars: int = 480) -> dict | None:
    """Rewrite `draft` naturally using only `fact_sheet`. None if unavailable/failed.

    Measured behaviour on live Opus 4.8: grounding holds (no invented facts), but the
    model reliably writes long -- so the length budget is stated up front and retried
    once. The caller still gates the result through husika.faithful; we never assume.
    """
    if not available():
        return None
    try:
        import anthropic
    except ImportError:
        return None

    system = SYSTEM.replace("aim for under 480 characters", f"HARD LIMIT {max_chars} characters")
    prompt = (
        "FACT SHEET (the only facts you may use):\n"
        f"{json.dumps(fact_sheet, indent=2, ensure_ascii=False)}\n\n"
        "DRAFT (already correct -- make it sound human, translate faithfully, keep every lever):\n"
        f"{draft}\n\n"
        f"HARD LIMIT: the message must be under {max_chars} characters. Count before you answer."
    )

    try:
        client = anthropic.Anthropic()
        data = _call(client, prompt, system)
        body = data["body"].strip()

        # One bounded retry when it writes long -- the common failure, per the audit.
        if len(body) > max_chars:
            retry = (
                f"{prompt}\n\nYour previous attempt was {len(body)} characters, which is too "
                f"long:\n{body}\n\nRewrite it under {max_chars} characters. Cut description, "
                f"not levers: keep the remembered disaster's name, the neighbour count, the "
                f"one action with its place and day, the deadline, the exact reply keyword, "
                f"and the sign-off."
            )
            data = _call(client, retry, system)
            body = data["body"].strip()

        return {
            "body": body,
            "facts_used": data.get("facts_used", []),
            "added_nothing": bool(data.get("added_nothing")),
            "model": MODEL,
        }
    except anthropic.AuthenticationError:
        return None                                # no valid credential -- keep the draft
    except (anthropic.APIError, json.JSONDecodeError, KeyError, StopIteration):
        return None                                # any failure -- keep the draft, never break
