from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

BASE = "https://api.openligadb.de"
LEAGUE = "bl1"
MAX_MATCHDAY = 38
SEASON_CACHE_TTL_HOURS = 168.0
USER_AGENT = "ml-for-kicktipp/1.0"
CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"

_SESSION = requests.Session()
_SESSION.headers.update({"User-Agent": USER_AGENT})


def _get(path: str, *, cache_ttl_hours: float = 6.0) -> Any:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe = path.strip("/").replace("/", "_")
    cache_file = CACHE_DIR / f"{safe}.json"
    if cache_file.exists():
        age_h = (time.time() - cache_file.stat().st_mtime) / 3600.0
        if age_h < cache_ttl_hours:
            return json.loads(cache_file.read_text(encoding="utf-8"))

    url = f"{BASE}{path}"
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            resp = _SESSION.get(url, timeout=90)
            if resp.status_code == 404:
                raise FileNotFoundError(path)
            resp.raise_for_status()
            data = resp.json()
            cache_file.write_text(json.dumps(data), encoding="utf-8")
            return data
        except Exception as e:
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"OpenLigaDB unreachable: {path}") from last_err


def get_current_matchday() -> dict[str, Any]:
    return _get(f"/getcurrentgroup/{LEAGUE}")


def get_matchday_matches(season: int | None = None, matchday: int | None = None) -> list[dict]:
    if season is None or matchday is None:
        return _get(f"/getmatchdata/{LEAGUE}")
    return _get(f"/getmatchdata/{LEAGUE}/{season}/{matchday}")


def get_season_matches(season: int) -> list[dict]:
    try:
        return _get(f"/getmatchdata/{LEAGUE}/{season}", cache_ttl_hours=SEASON_CACHE_TTL_HOURS)
    except FileNotFoundError:
        return []


def load_consecutive_finished_rows(season: int) -> list[dict]:
    rows: list[dict] = []
    seen: set[int] = set()
    for md in range(1, MAX_MATCHDAY + 1):
        batch = get_matchday_matches(season, md)
        if not batch or not all(m.get("matchIsFinished") for m in batch):
            break
        for m in batch:
            row = match_row(m)
            if row and row["match_id"] not in seen:
                seen.add(row["match_id"])
                rows.append(row)
    return rows


def get_league_season_matches(league_shortcut: str, season: int) -> list[dict]:
    try:
        return _get(f"/getmatchdata/{league_shortcut}/{season}", cache_ttl_hours=SEASON_CACHE_TTL_HOURS)
    except (FileNotFoundError, RuntimeError):
        return []


def final_score(match: dict) -> tuple[int, int] | None:
    if not match.get("matchIsFinished"):
        return None
    for r in match.get("matchResults") or []:
        if r.get("resultTypeID") == 2:
            return int(r["pointsTeam1"]), int(r["pointsTeam2"])
    return None


def parse_match_datetime(match: dict) -> datetime | None:
    raw = match.get("matchDateTime")
    return datetime.fromisoformat(raw) if raw else None


def upcoming_row(match: dict) -> dict:
    dt = parse_match_datetime(match)
    group = match.get("group") or {}
    return {
        "match_id": match["matchID"],
        "season": match.get("leagueSeason"),
        "matchday": group.get("groupOrderID"),
        "datetime": dt,
        "weekday": dt.weekday() if dt else None,
        "home_team": match["team1"]["teamName"],
        "away_team": match["team2"]["teamName"],
    }


def match_row(match: dict) -> dict | None:
    score = final_score(match)
    row = upcoming_row(match)
    if score is None or row["datetime"] is None:
        return None
    return {**row, "home_goals": score[0], "away_goals": score[1]}
