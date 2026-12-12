from __future__ import annotations

import numpy as np


def _blend_goal_expectation(
    model_lam: float,
    form_goals_pg: float,
    form_xg_pg: float,
    elo_advantage: float,
) -> float:
    lam = 0.45 * model_lam + 0.25 * form_goals_pg + 0.15 * form_xg_pg
    lam += 0.15 * form_goals_pg
    if elo_advantage > 0:
        lam *= 1.0 + min(0.12, elo_advantage / 2400.0)
    elif elo_advantage < 0:
        lam *= 1.0 - min(0.10, abs(elo_advantage) / 2600.0)
    return lam


def kicktipp_score(lam_h: float, lam_a: float, feats: dict[str, float]) -> tuple[int, int]:
    elo_diff = feats["elo_diff"]
    lam_h = _blend_goal_expectation(lam_h, feats["home_form_gf"], feats["home_form_xgf"], elo_diff)
    lam_a = _blend_goal_expectation(lam_a, feats["away_form_gf"], feats["away_form_xgf"], -elo_diff)

    gh = int(np.clip(round(lam_h), 0, 5))
    ga = int(np.clip(round(lam_a), 0, 5))

    if (lam_a > lam_h + 0.18 and gh > ga) or (lam_h > lam_a + 0.18 and ga > gh):
        return ga, gh
    if gh != ga:
        return gh, ga

    ppg_diff = feats["home_season_ppg"] - feats["away_season_ppg"]
    table_edge = ppg_diff * 130.0
    form_pts_edge = (feats["home_form_pts"] - feats["away_form_pts"]) * 90.0
    form_goals_edge = (feats["home_form_gf"] - feats["away_form_gf"]) * 70.0
    edge = 0.20 * elo_diff + 0.45 * table_edge + 0.25 * form_pts_edge + 0.10 * form_goals_edge

    is_tight_match = lam_h < 1.45 and lam_a < 1.45 and abs(ppg_diff) < 0.35 and abs(edge) < 35
    if is_tight_match:
        return gh, ga
    if edge > 12:
        return min(gh + 1, 5), ga
    if edge < -12:
        return gh, min(ga + 1, 5)
    return gh, ga
