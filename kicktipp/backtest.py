from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd

from .baselines import STRATEGY_LABELS, baseline_picks, points_for_pick
from .features import FEATURE_COLUMNS
from .football_data_xg import lookup_odds
from .matchday_window import LIVE_PREDICTION_PATH, prediction_gate
from .metrics import exact_hit, kicktipp_points, margin_hit, rate_summary, tendency_hit
from .openliga import get_matchday_matches, get_season_matches, load_consecutive_finished_rows, match_row
from .predictor import BundesligaPredictor, ModelBackend
from .scoring import kicktipp_score

FALLBACK_SEASON = 2025
MIN_TRAIN_ROWS = 120


def _detect_season() -> int:
    try:
        raw = get_matchday_matches()
        if raw:
            return int(raw[0].get("leagueSeason", FALLBACK_SEASON))
    except Exception:
        pass
    return FALLBACK_SEASON


def _match_flags(pick: str, actual: str) -> dict:
    return {
        "exact": exact_hit(pick, actual),
        "tendency": tendency_hit(pick, actual),
        "margin": margin_hit(pick, actual),
        "kicktipp_points": kicktipp_points(pick, actual),
    }


def _load_finished_matches(train_seasons: tuple[int, ...], season: int) -> pd.DataFrame:
    rows: list[dict] = []
    for year in train_seasons:
        if year == season:
            rows.extend(load_consecutive_finished_rows(year))
        else:
            rows.extend(row for m in get_season_matches(year) if (row := match_row(m)))
    if not rows:
        raise RuntimeError("No match data for backtest.")
    return pd.DataFrame(rows).sort_values("datetime").reset_index(drop=True)


def _backtest_match(predictor: BundesligaPredictor, match: pd.Series) -> tuple[dict, dict[str, str | None]]:
    home, away, kickoff = match["home_team"], match["away_team"], match["datetime"]
    feats = predictor.builder.snapshot(home, away, kickoff, int(match["weekday"]))
    x = pd.DataFrame([feats])[FEATURE_COLUMNS].astype(float).fillna(0.0)
    lam_h, lam_a = predictor.expected_goals(x)
    goals_home, goals_away = kicktipp_score(lam_h, lam_a, feats)
    pick = f"{goals_home}:{goals_away}"
    actual = f"{int(match['home_goals'])}:{int(match['away_goals'])}"
    fixture = {
        "home": home,
        "away": away,
        "pick": pick,
        "actual": actual,
        "kickoff": kickoff.strftime("%a %d.%m.%Y %H:%M"),
        "expected_xg": f"{lam_h:.2f}:{lam_a:.2f}",
        **_match_flags(pick, actual),
    }
    odds = lookup_odds(predictor.xg_history, kickoff, home, away)
    return fixture, {"model": pick, **baseline_picks(feats, odds)}


def _strategy_summary(strategy_id: str, points: int, games: int, total_games: int) -> dict:
    return {
        "id": strategy_id,
        "label": STRATEGY_LABELS[strategy_id],
        "kicktipp_points": points,
        "kicktipp_points_max": games * 4,
        "kicktipp_points_avg": round(points / games, 2) if games else 0.0,
        "games": games,
        "coverage_pct": round(100.0 * games / total_games, 1) if total_games else 0.0,
    }


def backtest_current_season(*, season: int | None = None, backend: ModelBackend = "poisson") -> dict:
    season = season or _detect_season()
    train_seasons = tuple(range(season - 2, season + 1))
    full = _load_finished_matches(train_seasons, season)
    season_df = full[full["season"] == season]
    if season_df.empty:
        raise RuntimeError(f"No finished matches for season {season}.")

    predictor = BundesligaPredictor(seasons=train_seasons, model_backend=backend)
    predictor.load_supplementary()

    matchday_blocks: list[dict] = []
    all_fixtures: list[dict] = []
    points = dict.fromkeys(STRATEGY_LABELS, 0)
    games = dict.fromkeys(STRATEGY_LABELS, 0)
    cumulative_by_matchday: list[dict] = []

    for matchday, matches in season_df.groupby("matchday"):
        train_df = full[full["datetime"] < matches["datetime"].min()]
        if len(train_df) < MIN_TRAIN_ROWS:
            continue

        predictor.fit(train_df)
        fixtures: list[dict] = []
        for _, match in matches.sort_values("datetime").iterrows():
            fixture, picks = _backtest_match(predictor, match)
            fixtures.append(fixture)
            for strategy_id, pick in picks.items():
                points[strategy_id] += points_for_pick(pick, fixture["actual"])
                games[strategy_id] += pick is not None

        all_fixtures.extend(fixtures)
        matchday_blocks.append(
            {"matchday": int(matchday), "stats": rate_summary(fixtures), "matches": fixtures}
        )
        cumulative_by_matchday.append({"matchday": int(matchday), **points})

    total_games = len(all_fixtures)
    return {
        "season": season,
        "season_stats": rate_summary(all_fixtures),
        "matchdays": matchday_blocks[::-1],
        "baseline_comparison": {
            "total_games": total_games,
            "strategies": [
                _strategy_summary(strategy_id, points[strategy_id], games[strategy_id], total_games)
                for strategy_id in STRATEGY_LABELS
            ],
            "cumulative_by_matchday": cumulative_by_matchday,
        },
    }


def predict_next_matchday_payload(backend: ModelBackend = "xgboost") -> dict:
    season = _detect_season()
    seasons = tuple(range(season - 2, season + 1))
    p = BundesligaPredictor(seasons=seasons, model_backend=backend)
    p.fit()
    df = p.predict_next_matchday()
    return {
        "season": season,
        "matchday": int(df["Matchday"].iloc[0]) if not df.empty else None,
        "predicted_at": datetime.now(timezone.utc).isoformat(),
        "matches": [
            {
                "home": row["Home"],
                "away": row["Away"],
                "pick": row["Pick"],
                "kickoff": row["Date"],
                "expected_xg": row["Expected (xG)"],
                "injuries": row["Injuries (H:A)"],
            }
            for _, row in df.iterrows()
        ],
    }


def save_live_prediction(*, backend: ModelBackend = "xgboost", force: bool = False) -> dict:
    if not force:
        gate = prediction_gate()
        if not gate["allowed"]:
            raise RuntimeError(gate["message"])
    payload = predict_next_matchday_payload(backend=backend)
    LIVE_PREDICTION_PATH.parent.mkdir(parents=True, exist_ok=True)
    LIVE_PREDICTION_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload
