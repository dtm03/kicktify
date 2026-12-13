"use client";

import { useEffect, useState } from "react";
import { MatchdayFeed } from "./MatchdayFeed";
import { SeasonSidebar } from "./SeasonSidebar";
import styles from "./page.module.css";
import type { BacktestData, LivePrediction, PredictionGate } from "./types";

async function fetchBacktest(): Promise<BacktestData> {
  const res = await fetch("/data/season_backtest.json");
  if (!res.ok) {
    throw new Error("Backtest-Daten fehlen (export_web_data ausführen).");
  }
  return res.json();
}

async function fetchGate(): Promise<PredictionGate | null> {
  try {
    const res = await fetch("/data/prediction_gate.json");
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

async function fetchLivePrediction(): Promise<LivePrediction> {
  const res = await fetch(`/data/live_prediction.json?ts=${Date.now()}`);
  if (!res.ok) {
    throw new Error(
      "Keine live_prediction.json — GitHub Action abwarten oder lokal predict_and_save.py ausführen und pushen.",
    );
  }
  return res.json();
}

function kickoffHint({ allowed, message, upcoming }: PredictionGate) {
  if (!upcoming) return undefined;
  const kickoff = `Erster Anpfiff ${upcoming.first_kickoff_display}`;
  return allowed ? kickoff : `${kickoff} · ${message}`;
}

export default function HomePage() {
  const [history, setHistory] = useState<BacktestData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [gate, setGate] = useState<PredictionGate | null>(null);
  const [prediction, setPrediction] = useState<LivePrediction | null>(null);
  const [isLoadingPrediction, setIsLoadingPrediction] = useState(false);
  const [predictionError, setPredictionError] = useState<string | null>(null);

  useEffect(() => {
    fetchBacktest()
      .then(setHistory)
      .catch((e: Error) => setLoadError(e.message));
    fetchGate().then(setGate);
  }, []);

  const showPrediction = async () => {
    setIsLoadingPrediction(true);
    setPredictionError(null);
    try {
      setPrediction(await fetchLivePrediction());
    } catch (e) {
      setPredictionError(
        e instanceof Error ? e.message : "Vorhersage konnte nicht geladen werden.",
      );
    } finally {
      setIsLoadingPrediction(false);
    }
  };

  const buttonLabel = gate?.upcoming
    ? `Vorhersage für Spieltag ${gate.upcoming.matchday} anzeigen`
    : "Nächste Vorhersage anzeigen";

  return (
    <main className={styles.layout}>
      {loadError && <p className={styles.error}>{loadError}</p>}
      {history && (
        <>
          <div className={styles.topBar}>
            <div className={styles.logo}>kicktify</div>
            <button
              type="button"
              className={styles.cta}
              onClick={showPrediction}
              disabled={isLoadingPrediction}
              title={gate ? kickoffHint(gate) : undefined}
            >
              {isLoadingPrediction ? "Vorhersage wird geladen…" : buttonLabel}
            </button>
            {predictionError && (
              <p className={styles.errorInline}>{predictionError}</p>
            )}
          </div>
          <MatchdayFeed
            matchdays={history.matchdays}
            prediction={prediction}
          />
          <SeasonSidebar history={history} />
        </>
      )}
    </main>
  );
}
