"""Husika Alert -- officer review console (Flask).

Serves the human-in-the-loop screen: an early-warning officer sees the detected
risk + the disaster this community remembers, reviews the AI-drafted action
alerts (per audience, per language, from a trusted messenger), and approves,
edits, or rejects each before broadcast. Broadcast is SIMULATED for the demo.

Run:  python app/server.py   ->  http://127.0.0.1:5000
"""
from __future__ import annotations

import sys
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR.parents[0] / "src"))

from husika.detector import detect, load_district          # noqa: E402
from husika.analog import most_similar                      # noqa: E402
from husika.nudge import compose                            # noqa: E402
from husika import pledges                                  # noqa: E402
from husika import llm                                      # noqa: E402

app = Flask(__name__, static_folder=str(APP_DIR / "static"), static_url_path="")

# The three community audiences the officer approves. The officer's own technical
# brief is shown as context in the situation panel, not as something to approve.
COMMUNITY_PLAN = [
    ("farmer", "sw", "sms"),
    ("pastoralist", "sw", "sms"),
    ("health_worker", "en", "whatsapp"),
]

# In-memory review state: alert_id -> {"status": ..., "body": ...}. Resets on restart.
_review: dict[str, dict] = {}


def _alert_dict(risk, analog, audience, lang, channel, polish: bool = False) -> dict:
    a = compose(risk, analog, audience, language=lang, channel=channel, polish=polish)
    aid = f"{risk.district_id}:{audience}"
    saved = _review.get(aid, {})
    d = a.to_dict()
    d["id"] = aid
    d["status"] = saved.get("status", "draft")
    if saved.get("body"):
        d["body"] = saved["body"]
    return d


def _situation(district_id: str, polish: bool = False) -> dict:
    d = load_district(district_id)
    risk = detect(d)
    analog = most_similar(risk)
    officer = compose(risk, analog, "officer", language="en", channel="brief")
    alerts = [_alert_dict(risk, analog, aud, lang, ch, polish=polish)
              for aud, lang, ch in COMMUNITY_PLAN]
    return {
        "district": {
            "id": d["district_id"], "name": d["name"], "country": d["country"],
            "population": d.get("population"),
            "languages": d.get("language_names", {}),
        },
        "raw_forecast": d["forecast"],
        "chirps": d.get("chirps"),
        "observed_source": d["observed"]["source"],
        "risk": risk.to_dict(),
        "analog": analog.to_dict() if analog else None,
        "memory_phrase": analog.memory_phrase() if analog else None,
        "officer_brief": officer.body,
        "llm_available": llm.available(),
        "alerts": alerts,
    }


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/situation")
def situation():
    district_id = request.args.get("district", "KE-TUR")
    polish = request.args.get("polish") in ("1", "true", "yes")
    try:
        return jsonify(_situation(district_id, polish=polish))
    except FileNotFoundError:
        return jsonify({"error": f"No data for district '{district_id}'."}), 404


@app.get("/api/alert")
def one_alert():
    """Recompose a single alert in a chosen language (powers the live EN/SW toggle)."""
    district_id = request.args.get("district", "KE-TUR")
    audience = request.args.get("audience", "farmer")
    lang = request.args.get("lang", "en")
    channel = request.args.get("channel", "sms")
    polish = request.args.get("polish") in ("1", "true", "yes")
    d = load_district(district_id)
    risk = detect(d)
    analog = most_similar(risk)
    return jsonify(_alert_dict(risk, analog, audience, lang, channel, polish=polish))


@app.post("/api/alert/<path:alert_id>")
def update_alert(alert_id: str):
    """Approve, reject, or edit-and-approve one alert."""
    payload = request.get_json(silent=True) or {}
    action = payload.get("action")
    if action not in {"approve", "reject", "edit", "reset"}:
        return jsonify({"error": "action must be approve, reject, edit, or reset"}), 400
    entry = _review.setdefault(alert_id, {})
    if action == "reset":
        _review.pop(alert_id, None)
        return jsonify({"id": alert_id, "status": "draft"})
    if action == "edit":
        entry["body"] = payload.get("body", entry.get("body", ""))
        entry["status"] = "approved"          # editing is an implicit approval of your edit
    else:
        entry["status"] = "approved" if action == "approve" else "rejected"
    return jsonify({"id": alert_id, "status": entry["status"], "body": entry.get("body")})


@app.post("/api/pledge")
def pledge():
    """Record one inbound 'YES' pledge. In deployment the SMS gateway webhook calls this.

    This is the loop that makes social proof honest: a household replies YES, the count
    rises, and the NEXT alert truthfully reports the higher number.
    """
    p = request.get_json(silent=True) or {}
    district_id = p.get("district", "KE-TUR")
    audience = p.get("audience", "farmer")
    up = pledges.record(district_id, audience, p.get("household", "sms-reply"))
    return jsonify({"district": district_id, "audience": audience, "uptake": up})


@app.post("/api/broadcast")
def broadcast():
    """SIMULATED broadcast of all approved alerts. No real SMS/WhatsApp is sent."""
    district_id = (request.get_json(silent=True) or {}).get("district", "KE-TUR")
    approved = [aid for aid, v in _review.items()
                if aid.startswith(district_id) and v.get("status") == "approved"]
    return jsonify({
        "simulated": True,
        "queued": len(approved),
        "alert_ids": approved,
        "message": f"{len(approved)} alert(s) queued to SMS + WhatsApp (simulated for this demo).",
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
