from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .openliga import get_current_matchday, get_matchday_matches, parse_match_datetime, upcoming_row

LIVE_PREDICTION_PATH = (
    Path(__file__).resolve().parent.parent / "web" / "public" / "data" / "live_prediction.json"
)


def _load_saved_prediction() -> dict | None:
    if not LIVE_PREDICTION_PATH.exists():
        return None
    try:
        return json.loads(LIVE_PREDICTION_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def _upcoming_matchday_bundle() -> dict:
    raw = get_matchday_matches()
    upcoming_rows = [upcoming_row(m) for m in raw if not m.get("matchIsFinished")]
    if not upcoming_rows:
        cur = get_current_matchday()
        md = int(cur["groupOrderID"]) + 1
        season = raw[0].get("leagueSeason") if raw else 2025
        nxt = get_matchday_matches(season, md)
        upcoming_rows = [upcoming_row(m) for m in nxt if not m.get("matchIsFinished")]

    upcoming_rows = [r for r in upcoming_rows if r.get("datetime") is not None]
    if not upcoming_rows:
        raise RuntimeError("No upcoming fixtures found.")

    matchday = int(upcoming_rows[0]["matchday"])
    season = int(upcoming_rows[0]["season"])
    kickoffs = sorted(r["datetime"] for r in upcoming_rows)
    first_ko = kickoffs[0]
    last_ko = kickoffs[-1]
    return {
        "season": season,
        "matchday": matchday,
        "first_kickoff": first_ko.isoformat(),
        "last_kickoff": last_ko.isoformat(),
        "first_kickoff_display": first_ko.strftime("%a %d.%m.%Y %H:%M"),
        "fixture_count": len(upcoming_rows),
    }


def prediction_gate() -> dict:
    bundle = _upcoming_matchday_bundle()
    saved = _load_saved_prediction()
    reasons: list[str] = []

    if datetime.now() >= datetime.fromisoformat(bundle["first_kickoff"]):
        reasons.append("Der Spieltag hat bereits begonnen.")

    if saved and saved.get("matchday") == bundle["matchday"]:
        reasons.append(
            f"Spieltag {bundle['matchday']} wurde bereits vorhergesagt "
            f"(Stand: {saved.get('predicted_at', '?')})."
        )

    return {
        "allowed": not reasons,
        "message": " ".join(reasons) or "Vorhersage möglich.",
        "upcoming": bundle,
        "saved_prediction_matchday": saved.get("matchday") if saved else None,
    }
