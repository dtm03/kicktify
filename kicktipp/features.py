from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np

from .team_names import normalize_team

INITIAL_ELO = 1500.0
ELO_K = 20.0
HOME_ELO_ADV = 65.0
FORM_WINDOW = 5
ELO_SEASON_SHRINK = 0.50
GOAL_TO_XG = 0.92


def _points(goals_for: int, goals_against: int) -> float:
    if goals_for > goals_against:
        return 3.0
    if goals_for == goals_against:
        return 1.0
    return 0.0


def _expected_score(elo_a: float, elo_b: float) -> float:
    return 1.0 / (1.0 + 10.0 ** ((elo_b - elo_a) / 400.0))


@dataclass
class TeamState:
    elo: float = INITIAL_ELO
    season_points: float = 0.0
    season_games: int = 0
    season_xgf: float = 0.0
    recent: deque = field(default_factory=lambda: deque(maxlen=FORM_WINDOW))
    recent_xg: deque = field(default_factory=lambda: deque(maxlen=FORM_WINDOW))
    extra_kickoffs: list[datetime] = field(default_factory=list)


def _form_stats(team: TeamState) -> tuple[float, float, float]:
    if not team.recent:
        return 1.3, 1.3, 1.0
    w_sum = pts = gf = ga = 0.0
    for idx, (goals_for, goals_against) in enumerate(reversed(team.recent)):
        w = 2.0 if idx < 3 else 1.0
        w_sum += w
        pts += w * _points(goals_for, goals_against)
        gf += w * goals_for
        ga += w * goals_against
    return pts / w_sum, gf / w_sum, ga / w_sum


def _xg_form(team: TeamState) -> tuple[float, float]:
    if not team.recent_xg:
        _, gf, ga = _form_stats(team)
        return gf * GOAL_TO_XG, ga * GOAL_TO_XG
    w_sum = xgf = xga = 0.0
    for idx, (xg_for, xg_against) in enumerate(reversed(team.recent_xg)):
        w = 2.0 if idx < 3 else 1.0
        w_sum += w
        xgf += w * xg_for
        xga += w * xg_against
    return xgf / w_sum, xga / w_sum


def _extra_load(team: TeamState, kickoff: datetime) -> tuple[int, int]:
    cutoff = kickoff - timedelta(days=14)
    recent_kickoffs = [dt for dt in team.extra_kickoffs if cutoff <= dt < kickoff]
    midweek = sum(1 for dt in recent_kickoffs if dt.weekday() <= 3)
    return len(recent_kickoffs), midweek


@dataclass
class FeatureBuilder:
    teams: dict[str, TeamState] = field(default_factory=lambda: defaultdict(TeamState))
    last_match_dt: dict[str, datetime] = field(default_factory=dict)
    aux_cursor: int = 0

    def snapshot(
        self,
        home: str,
        away: str,
        kickoff: datetime,
        weekday: int,
        *,
        home_injuries: int = 0,
        away_injuries: int = 0,
    ) -> dict[str, float]:
        home, away = normalize_team(home), normalize_team(away)
        h, a = self.teams[home], self.teams[away]
        h_form_pts, h_gf, h_ga = _form_stats(h)
        a_form_pts, a_gf, a_ga = _form_stats(a)
        h_xgf, h_xga = _xg_form(h)
        a_xgf, a_xga = _xg_form(a)

        h_ppg_season = h.season_points / h.season_games if h.season_games else 1.3
        a_ppg_season = a.season_points / a.season_games if a.season_games else 1.3
        h_season_xgf = h.season_xgf / h.season_games if h.season_games else 1.35
        a_season_xgf = a.season_xgf / a.season_games if a.season_games else 1.35

        h_rest = self._rest_days(home, kickoff)
        a_rest = self._rest_days(away, kickoff)
        h_extra, h_mid = _extra_load(h, kickoff)
        a_extra, a_mid = _extra_load(a, kickoff)

        elo_home_adj = h.elo + HOME_ELO_ADV
        return {
            "home_elo": h.elo,
            "away_elo": a.elo,
            "elo_diff": elo_home_adj - a.elo,
            "home_form_pts": h_form_pts,
            "away_form_pts": a_form_pts,
            "home_form_gf": h_gf,
            "home_form_ga": h_ga,
            "away_form_gf": a_gf,
            "away_form_ga": a_ga,
            "home_form_xgf": h_xgf,
            "home_form_xga": h_xga,
            "away_form_xgf": a_xgf,
            "away_form_xga": a_xga,
            "home_season_ppg": h_ppg_season,
            "away_season_ppg": a_ppg_season,
            "home_season_xgf": h_season_xgf,
            "away_season_xgf": a_season_xgf,
            "home_rest_days": h_rest,
            "away_rest_days": a_rest,
            "home_extra_14d": float(h_extra),
            "away_extra_14d": float(a_extra),
            "home_midweek_14d": float(h_mid),
            "away_midweek_14d": float(a_mid),
            "home_injuries": float(home_injuries),
            "away_injuries": float(away_injuries),
            "weekday": float(weekday),
            "is_friday": 1.0 if weekday == 4 else 0.0,
            "is_saturday": 1.0 if weekday == 5 else 0.0,
            "is_sunday": 1.0 if weekday == 6 else 0.0,
        }

    def _rest_days(self, team: str, kickoff: datetime) -> float:
        prev = self.last_match_dt.get(team)
        if prev is None:
            return 7.0
        delta = (kickoff - prev).total_seconds() / 86400.0
        return float(np.clip(delta, 2.0, 14.0))

    def observe(
        self,
        home: str,
        away: str,
        home_goals: int,
        away_goals: int,
        kickoff: datetime,
        *,
        new_season: bool = False,
        home_xg: float | None = None,
        away_xg: float | None = None,
    ) -> None:
        home, away = normalize_team(home), normalize_team(away)
        if new_season:
            for st in self.teams.values():
                st.elo = INITIAL_ELO + ELO_SEASON_SHRINK * (st.elo - INITIAL_ELO)
                st.season_points = 0.0
                st.season_games = 0
                st.season_xgf = 0.0
                st.extra_kickoffs = []
                st.recent.clear()
                st.recent_xg.clear()

        hx = home_xg if home_xg is not None else home_goals * GOAL_TO_XG
        ax = away_xg if away_xg is not None else away_goals * GOAL_TO_XG

        h, a = self.teams[home], self.teams[away]
        hp = _points(home_goals, away_goals)
        ap = _points(away_goals, home_goals)

        for st, pts, gf, ga, xgf, xga in (
            (h, hp, home_goals, away_goals, hx, ax),
            (a, ap, away_goals, home_goals, ax, hx),
        ):
            st.season_points += pts
            st.season_games += 1
            st.season_xgf += xgf
            st.recent.append((gf, ga))
            st.recent_xg.append((xgf, xga))

        exp_home = _expected_score(h.elo + HOME_ELO_ADV, a.elo)
        exp_away = 1.0 - exp_home
        act_home = 1.0 if home_goals > away_goals else (0.5 if home_goals == away_goals else 0.0)
        act_away = 1.0 - act_home
        h.elo += ELO_K * (act_home - exp_home)
        a.elo += ELO_K * (act_away - exp_away)

        self.last_match_dt[home] = kickoff
        self.last_match_dt[away] = kickoff

    def observe_auxiliary(
        self,
        home: str,
        away: str,
        home_goals: int,
        away_goals: int,
        kickoff: datetime,
        *,
        is_european: bool = False,
    ) -> None:
        home, away = normalize_team(home), normalize_team(away)
        weight = 0.65 if is_european else 0.45
        h, a = self.teams[home], self.teams[away]
        hx, ax = home_goals * GOAL_TO_XG * weight, away_goals * GOAL_TO_XG * weight

        h.recent.append((int(round(home_goals * weight)), int(round(away_goals * weight))))
        a.recent.append((int(round(away_goals * weight)), int(round(home_goals * weight))))
        h.recent_xg.append((hx, ax))
        a.recent_xg.append((ax, hx))
        h.extra_kickoffs.append(kickoff)
        a.extra_kickoffs.append(kickoff)

        for team in (home, away):
            self.last_match_dt[team] = max(kickoff, self.last_match_dt.get(team, kickoff))


FEATURE_COLUMNS = [
    "home_elo",
    "away_elo",
    "elo_diff",
    "home_form_pts",
    "away_form_pts",
    "home_form_gf",
    "home_form_ga",
    "away_form_gf",
    "away_form_ga",
    "home_form_xgf",
    "home_form_xga",
    "away_form_xgf",
    "away_form_xga",
    "home_season_ppg",
    "away_season_ppg",
    "home_season_xgf",
    "away_season_xgf",
    "home_rest_days",
    "away_rest_days",
    "home_extra_14d",
    "away_extra_14d",
    "home_midweek_14d",
    "away_midweek_14d",
    "home_injuries",
    "away_injuries",
    "weekday",
    "is_friday",
    "is_saturday",
    "is_sunday",
]
