import type { BaselineComparison } from "./BaselineComparison";

export type Stats = {
  total: number;
  exact: number;
  tendency: number;
  margin: number;
  exact_pct: number;
  tendency_pct: number;
  margin_pct: number;
  kicktipp_points: number;
  kicktipp_points_max: number;
  kicktipp_points_avg: number;
};

type Match = {
  home: string;
  away: string;
  pick: string;
  kickoff: string;
  expected_xg: string;
};

type PlayedMatch = Match & {
  actual: string;
  exact: boolean;
  tendency: boolean;
  margin: boolean;
  kicktipp_points: number;
};

export type PlayedMatchday = {
  matchday: number;
  stats: Stats;
  matches: PlayedMatch[];
};

export type BacktestData = {
  season: number;
  generated_at?: string;
  season_stats: Stats;
  matchdays: PlayedMatchday[];
  baseline_comparison?: BaselineComparison;
};

export type LivePrediction = {
  matchday: number | null;
  matches: Match[];
};

export type PredictionGate = {
  allowed: boolean;
  message: string;
  upcoming?: {
    matchday: number;
    first_kickoff_display: string;
  };
};
