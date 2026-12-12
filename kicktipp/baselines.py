from __future__ import annotations

import numpy as np

from .metrics import kicktipp_points

STRATEGY_LABELS: dict[str, str] = {
    "model": "Unser Modell",
    "home": "Immer Heimsieg (2:1)",
    "table": "Bessere Tabellenform (PPG)",
    "form_xg": "Bessere Form-xG",
    "bookmaker": "Buchmacher-Favorit (Bet365)",
}


def _pick_table_ppg(feats: dict[str, float]) -> str:
    h = feats["home_season_ppg"]
    a = feats["away_season_ppg"]
    if abs(h - a) < 0.15:
        return "1:1"
    return "2:1" if h > a else "1:2"


def _pick_form_xg(feats: dict[str, float]) -> str:
    gh = int(np.clip(round(float(feats["home_form_xgf"])), 0, 5))
    ga = int(np.clip(round(float(feats["away_form_xgf"])), 0, 5))
    if gh == 0 and ga == 0:
        return "1:1"
    return f"{gh}:{ga}"


def _pick_bookmaker_favorite(odds: tuple[float, float, float] | None) -> str | None:
    if odds is None or not np.isfinite(odds).all() or min(odds) <= 0:
        return None
    home, draw, away = odds
    return min(("2:1", home), ("1:1", draw), ("1:2", away), key=lambda pick: pick[1])[0]


def baseline_picks(feats: dict[str, float], odds: tuple[float, float, float] | None) -> dict[str, str | None]:
    return {
        "home": "2:1",
        "table": _pick_table_ppg(feats),
        "form_xg": _pick_form_xg(feats),
        "bookmaker": _pick_bookmaker_favorite(odds),
    }


def points_for_pick(pick: str | None, actual: str) -> int:
    return kicktipp_points(pick, actual) if pick else 0
