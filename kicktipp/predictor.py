from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd
from sklearn.linear_model import PoissonRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .dixon_coles import fit_rho
from .extra_fixtures import load_auxiliary_fixtures
from .features import FEATURE_COLUMNS, FeatureBuilder
from .football_data_xg import load_all_xg, lookup_xg
from .injuries import fetch_injury_counts, injury_penalty
from .openliga import (
    get_current_matchday,
    get_matchday_matches,
    get_season_matches,
    match_row,
    upcoming_row,
)
from .scoring import kicktipp_score
from .team_names import normalize_team

DEFAULT_SEASONS = tuple(range(2023, 2027))
ModelBackend = Literal["poisson", "xgboost"]


@dataclass
class BundesligaPredictor:
    seasons: tuple[int, ...] = DEFAULT_SEASONS
    model_backend: ModelBackend = "xgboost"
    use_dixon_coles: bool = False
    home_model: Pipeline | None = None
    away_model: Pipeline | None = None
    history: pd.DataFrame | None = None
    builder: FeatureBuilder | None = None
    xg_history: pd.DataFrame | None = None
    aux_fixtures: pd.DataFrame | None = None
    dixon_coles_rho: float = 0.0
    injury_counts: dict[str, int] = field(default_factory=dict)

    def _make_pipeline(self) -> Pipeline:
        if self.model_backend == "xgboost":
            from xgboost import XGBRegressor

            reg = XGBRegressor(
                objective="count:poisson",
                n_estimators=450,
                max_depth=4,
                learning_rate=0.05,
                subsample=0.85,
                colsample_bytree=0.85,
                reg_lambda=1.0,
                random_state=42,
                n_jobs=4,
            )
        else:
            reg = PoissonRegressor(alpha=0.05, max_iter=5000)
        return Pipeline([("scale", StandardScaler()), ("reg", reg)])

    def load_supplementary(self) -> None:
        self.xg_history = load_all_xg(self.seasons)
        self.aux_fixtures = load_auxiliary_fixtures(self.seasons)
        try:
            self.injury_counts = fetch_injury_counts()
        except Exception:
            self.injury_counts = {}

    def load_history(self) -> pd.DataFrame:
        rows: list[dict] = []
        for season in self.seasons:
            for m in get_season_matches(season):
                row = match_row(m)
                if row:
                    rows.append(row)
        if not rows:
            raise RuntimeError("No historical matches loaded from OpenLigaDB.")
        df = pd.DataFrame(rows).sort_values("datetime").reset_index(drop=True)
        self.history = df
        return df

    def _replay_aux_until(self, builder: FeatureBuilder, until: pd.Timestamp) -> None:
        aux = self.aux_fixtures
        if aux is None:
            return
        while builder.aux_cursor < len(aux) and aux.iloc[builder.aux_cursor]["datetime"] < until:
            r = aux.iloc[builder.aux_cursor]
            builder.observe_auxiliary(
                r["home_team"],
                r["away_team"],
                int(r["home_goals"]),
                int(r["away_goals"]),
                r["datetime"],
                is_european=bool(r["is_european"]),
            )
            builder.aux_cursor += 1

    def _replay_features(self, builder: FeatureBuilder, df: pd.DataFrame) -> Iterator[dict[str, float]]:
        if self.xg_history is None:
            self.load_supplementary()
        current_season = None

        for _, r in df.iterrows():
            new_season = current_season is not None and r["season"] != current_season
            if new_season:
                builder.aux_cursor = 0
            current_season = r["season"]
            self._replay_aux_until(builder, r["datetime"])

            yield builder.snapshot(r["home_team"], r["away_team"], r["datetime"], int(r["weekday"]))

            home_xg, away_xg = lookup_xg(
                self.xg_history, r["datetime"], r["home_team"], r["away_team"]
            ) or (None, None)
            builder.observe(
                r["home_team"],
                r["away_team"],
                int(r["home_goals"]),
                int(r["away_goals"]),
                r["datetime"],
                new_season=new_season,
                home_xg=home_xg,
                away_xg=away_xg,
            )

    def fit(self, df: pd.DataFrame | None = None) -> BundesligaPredictor:
        train = df if df is not None else self.load_history()
        self.builder = FeatureBuilder()
        feats = pd.DataFrame(self._replay_features(self.builder, train))
        x = feats[FEATURE_COLUMNS].astype(float).fillna(0.0)
        seasons = train["season"].to_numpy()
        max_season = seasons.max()
        weights = np.where(
            seasons == max_season,
            1.0,
            np.where(seasons == max_season - 1, 0.55, 0.22),
        )
        home_goals = train["home_goals"].to_numpy()
        away_goals = train["away_goals"].to_numpy()
        self.home_model = self._make_pipeline()
        self.away_model = self._make_pipeline()
        self.home_model.fit(x, home_goals, reg__sample_weight=weights)
        self.away_model.fit(x, away_goals, reg__sample_weight=weights)

        if self.use_dixon_coles:
            self.dixon_coles_rho = fit_rho(
                self.home_model.predict(x),
                self.away_model.predict(x),
                home_goals,
                away_goals,
            )
        return self

    def expected_goals(self, x: pd.DataFrame) -> tuple[float, float]:
        if self.home_model is None or self.away_model is None:
            raise RuntimeError("Model not trained — call .fit() first.")
        lam_h = float(np.clip(float(self.home_model.predict(x)[0]), 0.25, 3.5))
        lam_a = float(np.clip(float(self.away_model.predict(x)[0]), 0.15, 3.0))
        return lam_h, lam_a

    def _upcoming_matches(self) -> list[dict]:
        raw = get_matchday_matches()
        upcoming = [upcoming_row(m) for m in raw if not m.get("matchIsFinished")]
        if not upcoming:
            cur = get_current_matchday()
            md = int(cur["groupOrderID"]) + 1
            season = upcoming_row(raw[0])["season"] if raw else self.seasons[-1]
            try:
                nxt = get_matchday_matches(season, md)
                upcoming = [upcoming_row(m) for m in nxt if not m.get("matchIsFinished")]
            except Exception:
                upcoming = []
        return upcoming

    def predict_next_matchday(self) -> pd.DataFrame:
        if self.builder is None:
            raise RuntimeError("Model not trained — call .fit() first.")

        try:
            self.injury_counts = fetch_injury_counts()
        except Exception as error:
            print(f"Injury data unavailable, predicting without it: {error}")

        matches = self._upcoming_matches()
        if not matches:
            raise RuntimeError("No upcoming matches found.")

        rows: list[dict] = []
        for m in matches:
            if m["datetime"] is None or m["weekday"] is None:
                continue
            home, away = m["home_team"], m["away_team"]
            hi = self.injury_counts.get(normalize_team(home), 0)
            ai = self.injury_counts.get(normalize_team(away), 0)
            feats = self.builder.snapshot(
                home,
                away,
                m["datetime"],
                int(m["weekday"]),
                home_injuries=hi,
                away_injuries=ai,
            )
            x = pd.DataFrame([feats])[FEATURE_COLUMNS].astype(float)
            lam_h, lam_a = self.expected_goals(x)
            lam_h *= injury_penalty(hi)
            lam_a *= injury_penalty(ai)
            gh, ga = kicktipp_score(lam_h, lam_a, feats)
            rows.append(
                {
                    "Matchday": m["matchday"],
                    "Date": m["datetime"].strftime("%a %d.%m.%Y %H:%M"),
                    "Home": home,
                    "Away": away,
                    "Pick": f"{gh}:{ga}",
                    "Expected (xG)": f"{lam_h:.2f}:{lam_a:.2f}",
                    "Injuries (H:A)": f"{hi}:{ai}",
                    "Model": self.model_backend,
                }
            )
        return pd.DataFrame(rows).sort_values("Date").reset_index(drop=True)

    def training_summary(self) -> dict[str, float]:
        if self.history is None or self.home_model is None or self.away_model is None:
            return {}
        df = self.history
        home_predictions, away_predictions = [], []
        for feats in self._replay_features(FeatureBuilder(), df):
            x = pd.DataFrame([feats])[FEATURE_COLUMNS].astype(float)
            home_predictions.append(float(self.home_model.predict(x)[0]))
            away_predictions.append(float(self.away_model.predict(x)[0]))
        mae_h = float(np.mean(np.abs(np.array(home_predictions) - df["home_goals"].values)))
        mae_a = float(np.mean(np.abs(np.array(away_predictions) - df["away_goals"].values)))
        return {
            "mae_home_goals": mae_h,
            "mae_away_goals": mae_a,
            "n_matches": float(len(df)),
            "dixon_coles_rho": float(self.dixon_coles_rho),
        }
