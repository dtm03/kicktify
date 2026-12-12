"use client";

import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  BaselineComparisonPanel,
  type BaselineComparison,
} from "./BaselineComparison";
import styles from "./page.module.css";

type Stats = {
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

type BacktestMatch = {
  home: string;
  away: string;
  pick: string;
  actual: string;
  kickoff: string;
  expected_xg: string;
  exact: boolean;
  tendency: boolean;
  margin: boolean;
  kicktipp_points: number;
};

type MatchdayBlock = {
  matchday: number;
  stats: Stats;
  matches: BacktestMatch[];
};

type BacktestData = {
  season: number;
  generated_at?: string;
  season_stats: Stats;
  matchdays: MatchdayBlock[];
  baseline_comparison?: BaselineComparison;
};

type LiveMatch = {
  home: string;
  away: string;
  pick: string;
  kickoff: string;
  expected_xg: string;
};

type LivePayload = {
  matchday: number | null;
  matches: LiveMatch[];
};

type PredictionGate = {
  allowed: boolean;
  message: string;
  upcoming?: {
    matchday: number;
    first_kickoff_display: string;
  };
};

type PredictedMatchday = {
  matchday: number;
  matches: LiveMatch[];
};

type FeedItem =
  | ({ kind: "backtest" } & MatchdayBlock)
  | ({ kind: "predicted" } & PredictedMatchday);

const FEED_WHEEL_GAIN = 0.52;
const MIN_PREDICT_MS = 5000;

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
    const res = await fetch("/api/status");
    return res.json();
  }
}

async function trainLivePrediction(): Promise<LivePayload> {
  const res = await fetch("/api/predict");
  const json = await res.json();
  if (!res.ok) throw new Error(json.error || res.statusText);
  return json;
}

async function fetchLivePrediction(): Promise<LivePayload> {
  const res = await fetch(`/data/live_prediction.json?ts=${Date.now()}`);
  if (!res.ok) {
    throw new Error(
      "Keine live_prediction.json — GitHub Action abwarten oder lokal predict_and_save.py ausführen und pushen.",
    );
  }
  return res.json();
}

function buildFeed(
  history: BacktestData | null,
  live: LivePayload | null,
): FeedItem[] {
  const played = (history?.matchdays ?? [])
    .map((block) => ({ kind: "backtest" as const, ...block }))
    .sort((a, b) => b.matchday - a.matchday);
  if (!live?.matchday || !live.matches.length) return played;
  return [
    { kind: "predicted", matchday: live.matchday, matches: live.matches },
    ...played.filter((item) => item.matchday !== live.matchday),
  ];
}

function isMobileStage() {
  return window.matchMedia("(max-width: 1000px)").matches;
}

function feedPanes(feed: HTMLElement) {
  return Array.from(
    feed.querySelectorAll<HTMLElement>("article[data-matchday]"),
  );
}

function nearestPaneIndex(feed: HTMLElement) {
  const anchor = feed.scrollTop + Math.min(80, feed.clientHeight * 0.2);
  let nearest = 0;
  let nearestDistance = Number.POSITIVE_INFINITY;
  feedPanes(feed).forEach((pane, i) => {
    const distance = Math.abs(pane.offsetTop - anchor);
    if (distance < nearestDistance) {
      nearestDistance = distance;
      nearest = i;
    }
  });
  return nearest;
}

function feedIndexAtScroll(feed: HTMLElement) {
  if (isMobileStage()) return nearestPaneIndex(feed);
  if (feed.clientHeight < 1) return 0;
  return Math.round(feed.scrollTop / feed.clientHeight);
}

function scrollFeedToIndex(feed: HTMLElement, index: number) {
  const top = isMobileStage()
    ? feedPanes(feed)[index]?.offsetTop
    : index * feed.clientHeight;
  if (top !== undefined) feed.scrollTo({ top, behavior: "smooth" });
}

function canScrollInDirection(element: HTMLElement, deltaY: number) {
  return deltaY > 0
    ? element.scrollTop + element.clientHeight < element.scrollHeight - 2
    : element.scrollTop > 2;
}

function StatCard({
  title,
  stats,
  field,
}: {
  title: string;
  stats: Stats;
  field: "exact" | "tendency" | "margin";
}) {
  const count = stats[field];
  const pct = stats[`${field}_pct` as const];
  return (
    <article className={styles.statCard}>
      <div className={styles.statTitle}>{title}</div>
      <div className={styles.statPct}>{pct}%</div>
      <div className={styles.statSub}>
        {count}/{stats.total} Spiele
      </div>
    </article>
  );
}

function PredictedMatchdayPane({ matchday, matches }: PredictedMatchday) {
  return (
    <article
      className={`${styles.matchdayPane} ${styles.matchdayPanePredicted}`}
      data-matchday={matchday}
    >
      <span className={styles.mdNum} aria-hidden="true">
        {String(matchday).padStart(2, "0")}
      </span>
      <div className={styles.slideBody} data-md-body>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Zeit</th>
              <th>Spiel</th>
              <th>Tipp</th>
              <th>xG</th>
            </tr>
          </thead>
          <tbody>
            {matches.map((m) => (
              <tr key={`${m.home}-${m.away}-${m.kickoff}`}>
                <td>{m.kickoff}</td>
                <td>
                  {m.home} – {m.away}
                </td>
                <td className={styles.pickCell}>{m.pick}</td>
                <td className={styles.muted}>{m.expected_xg}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  );
}

function MatchdayPane({ matchday, stats, matches }: MatchdayBlock) {
  return (
    <article className={styles.matchdayPane} data-matchday={matchday}>
      <span className={styles.mdNum} aria-hidden="true">
        {String(matchday).padStart(2, "0")}
      </span>
      <header className={styles.slideHead}>
        <div className={styles.matchdayStats}>
          <span>Exakt {stats.exact_pct}%</span>
          <span>Tendenz {stats.tendency_pct}%</span>
          <span>Abstand {stats.margin_pct}%</span>
          <span className={styles.pointsBadge}>
            {stats.kicktipp_points} Pkt
          </span>
        </div>
      </header>
      <div className={styles.slideBody} data-md-body>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Zeit</th>
              <th>Spiel</th>
              <th>Tipp</th>
              <th>Ergebnis</th>
              <th>Ex</th>
              <th>Td</th>
              <th>Ab</th>
              <th>Pkt</th>
            </tr>
          </thead>
          <tbody>
            {matches.map((m) => (
              <tr
                key={`${m.home}-${m.kickoff}`}
                className={m.kicktipp_points > 0 ? styles.ok : styles.miss}
              >
                <td>{m.kickoff}</td>
                <td>
                  {m.home} – {m.away}
                </td>
                <td>{m.pick}</td>
                <td>{m.actual}</td>
                <td>{m.exact ? "✓" : "✗"}</td>
                <td>{m.tendency ? "✓" : "✗"}</td>
                <td>{m.margin ? "✓" : "✗"}</td>
                <td>{m.kicktipp_points}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  );
}

export default function HomePage() {
  const [history, setHistory] = useState<BacktestData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [live, setLive] = useState<LivePayload | null>(null);
  const [predicting, setPredicting] = useState(false);
  const [predictError, setPredictError] = useState<string | null>(null);
  const [gate, setGate] = useState<PredictionGate | null>(null);

  const [activeIdx, setActiveIdx] = useState(0);
  const railRef = useRef<HTMLElement>(null);
  const feedRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLElement>(null);
  const sideRef = useRef<HTMLElement>(null);
  const pairHeightRef = useRef(0);
  const scrollToPredictionRef = useRef(false);

  const feedItems = useMemo(() => buildFeed(history, live), [history, live]);

  useEffect(() => {
    Promise.all([
      fetchBacktest().then(setHistory),
      fetchGate().then(setGate),
    ]).catch((e: Error) => setLoadError(e.message));
  }, []);

  const go = useCallback(
    (to: number) => {
      if (to < 0 || to >= feedItems.length) return;
      if (feedRef.current) scrollFeedToIndex(feedRef.current, to);
      setActiveIdx(to);
    },
    [feedItems.length],
  );

  useEffect(() => {
    if (!live || !scrollToPredictionRef.current) return;
    scrollToPredictionRef.current = false;
    const t = requestAnimationFrame(() => go(0));
    return () => cancelAnimationFrame(t);
  }, [live, go]);

  useLayoutEffect(() => {
    const side = sideRef.current;
    const stage = stageRef.current;
    const feed = feedRef.current;
    const rail = railRef.current;
    if (!side || !stage || !feed || !rail) return;

    const desktop = window.matchMedia("(min-width: 1001px)");

    const setPairHeight = (height: string) => {
      for (const { style } of [side, stage]) {
        style.height = height;
        style.minHeight = height;
      }
    };

    const setFeedHeight = (height: string) => {
      feed.style.height = height;
      feed.style.maxHeight = height;
    };

    const syncMobileFeed = () => {
      const prevScroll = feed.scrollTop;
      setPairHeight("");
      setFeedHeight("");
      rail.style.maxHeight = "";
      feed.style.removeProperty("--pane-h");

      const viewportH = Math.ceil(feed.clientHeight);
      if (viewportH < 120) return;

      pairHeightRef.current = viewportH;
      setFeedHeight(`${viewportH}px`);
      if (prevScroll > 0) feed.scrollTop = prevScroll;
    };

    const syncDesktopPair = () => {
      const prevHeight = pairHeightRef.current;
      setPairHeight("");
      setFeedHeight(`${prevHeight || 1}px`);
      if (prevHeight > 0) feed.style.setProperty("--pane-h", `${prevHeight}px`);

      const sideH = Math.ceil(side.offsetHeight);
      if (sideH < 1 || sideH === prevHeight) return;

      pairHeightRef.current = sideH;
      setPairHeight(`${sideH}px`);
      setFeedHeight(`${sideH}px`);
      feed.style.setProperty("--pane-h", `${sideH}px`);
      rail.style.maxHeight = `${sideH}px`;
    };

    const syncPairHeight = () =>
      desktop.matches ? syncDesktopPair() : syncMobileFeed();

    syncPairHeight();
    const t = window.setTimeout(syncPairHeight, 50);
    const t2 = window.setTimeout(syncPairHeight, 280);
    const ro = new ResizeObserver(() => requestAnimationFrame(syncPairHeight));
    ro.observe(side);
    ro.observe(stage);
    desktop.addEventListener("change", syncPairHeight);
    window.addEventListener("resize", syncPairHeight);
    return () => {
      window.clearTimeout(t);
      window.clearTimeout(t2);
      ro.disconnect();
      desktop.removeEventListener("change", syncPairHeight);
      window.removeEventListener("resize", syncPairHeight);
    };
  }, [history, live, feedItems.length]);

  useEffect(() => {
    const feed = feedRef.current;
    const stage = stageRef.current;
    if (!feed || !stage) return;

    let frame = 0;

    const onScroll = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const lastIndex = feedItems.length - 1;
        setActiveIdx(Math.max(0, Math.min(lastIndex, feedIndexAtScroll(feed))));
      });
    };

    const onWheel = (e: WheelEvent) => {
      if (isMobileStage() || Math.abs(e.deltaY) < 2) return;
      const body =
        e.target instanceof Element
          ? e.target.closest<HTMLElement>("[data-md-body]")
          : null;
      if (body && canScrollInDirection(body, e.deltaY)) return;

      const atTop = feed.scrollTop <= 0;
      const atBottom =
        feed.scrollTop + feed.clientHeight >= feed.scrollHeight - 2;
      if ((e.deltaY < 0 && atTop) || (e.deltaY > 0 && atBottom)) return;

      e.preventDefault();
      feed.scrollTop += e.deltaY * FEED_WHEEL_GAIN;
    };

    feed.addEventListener("scroll", onScroll, { passive: true });
    stage.addEventListener("wheel", onWheel, { passive: false });
    onScroll();
    return () => {
      feed.removeEventListener("scroll", onScroll);
      stage.removeEventListener("wheel", onWheel);
      cancelAnimationFrame(frame);
    };
  }, [feedItems.length, history]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const next =
        e.key === "ArrowDown" || e.key === "ArrowRight" || e.key === "PageDown";
      const prev =
        e.key === "ArrowUp" || e.key === "ArrowLeft" || e.key === "PageUp";
      if (!next && !prev) return;
      const to = activeIdx + (next ? 1 : -1);
      if (to < 0 || to >= feedItems.length) return;
      e.preventDefault();
      go(to);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [activeIdx, feedItems.length, go]);

  useEffect(() => {
    const rail = railRef.current;
    const btn = document.getElementById(`rail-${activeIdx}`);
    if (!rail || !btn) return;
    rail.scrollTo({
      top: btn.offsetTop - rail.clientHeight / 2 + btn.clientHeight / 2,
      left: btn.offsetLeft - rail.clientWidth / 2 + btn.clientWidth / 2,
      behavior: "smooth",
    });
  }, [activeIdx, feedItems.length]);

  const predictNext = async () => {
    setPredicting(true);
    setPredictError(null);
    const started = Date.now();
    try {
      const params = new URLSearchParams(window.location.search);
      const trainLive =
        params.get("train") === "1" && process.env.NODE_ENV === "development";
      const data = await (trainLive
        ? trainLivePrediction()
        : fetchLivePrediction());

      const wait = MIN_PREDICT_MS - (Date.now() - started);
      if (wait > 0) await new Promise((resolve) => setTimeout(resolve, wait));

      setLive(data);
      scrollToPredictionRef.current = true;
    } catch (e) {
      setPredictError(e instanceof Error ? e.message : "Prediction failed");
    } finally {
      setPredicting(false);
    }
  };

  const label = gate?.upcoming
    ? `Spieltag ${gate.upcoming.matchday} predicten`
    : "Nächsten Spieltag predicten";

  return (
    <>
      <main className={styles.layout}>
        {loadError && <p className={styles.error}>{loadError}</p>}
        {history && (
          <>
            <div className={styles.topBar}>
              <div className={styles.logo}>kicktify</div>
              <button
                type="button"
                className={styles.cta}
                onClick={predictNext}
                disabled={predicting}
                title={
                  gate?.upcoming
                    ? `Erster Anpfiff ${gate.upcoming.first_kickoff_display}${!gate.allowed ? ` · ${gate.message}` : ""}`
                    : undefined
                }
              >
                {predicting ? "Vorhersage wird geladen…" : label}
              </button>
              {predictError && (
                <p className={styles.errorInline}>{predictError}</p>
              )}
            </div>
            <section className={styles.stage} ref={stageRef}>
              <nav className={styles.rail} ref={railRef} aria-label="Spieltage">
                {feedItems.map((item, i) => {
                  const isPredicted = item.kind === "predicted";
                  const isActive = i === activeIdx;
                  return (
                    <button
                      key={`${item.kind}-${item.matchday}`}
                      id={`rail-${i}`}
                      type="button"
                      className={[
                        styles.railBtn,
                        isPredicted && styles.railPredicted,
                        isActive && styles.railActive,
                        isPredicted && isActive && styles.railActivePredicted,
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      onClick={() => go(i)}
                      title={
                        isPredicted
                          ? "Vorhersage (noch keine Ergebnisse)"
                          : undefined
                      }
                    >
                      {item.matchday}
                    </button>
                  );
                })}
              </nav>
              <div className={styles.feed} ref={feedRef}>
                {feedItems.map((item) =>
                  item.kind === "predicted" ? (
                    <PredictedMatchdayPane
                      key={`predicted-${item.matchday}`}
                      matchday={item.matchday}
                      matches={item.matches}
                    />
                  ) : (
                    <MatchdayPane
                      key={`backtest-${item.matchday}`}
                      matchday={item.matchday}
                      stats={item.stats}
                      matches={item.matches}
                    />
                  ),
                )}
              </div>
            </section>

            <aside className={styles.side} ref={sideRef}>
              <p className={styles.muted}>
                Saison {history.season}
                {history.generated_at
                  ? ` · Stand ${new Date(history.generated_at).toLocaleString("de-DE")}`
                  : ""}
              </p>
              <article className={styles.pointsHero}>
                <div className={styles.pointsTitle}>
                  Kicktipp-Punkte (Saison)
                </div>
                <div
                  className={styles.pointsScore}
                  aria-label={`${history.season_stats.kicktipp_points} von ${history.season_stats.kicktipp_points_max} Punkten`}
                >
                  <span className={styles.pointsValue}>
                    {history.season_stats.kicktipp_points}
                  </span>
                  <span className={styles.pointsSlash} aria-hidden>
                    /
                  </span>
                  <span className={styles.pointsMax}>
                    {history.season_stats.kicktipp_points_max}
                  </span>
                </div>
                <p className={styles.pointsSub}>
                  Ø {history.season_stats.kicktipp_points_avg} Punkte pro Spiel
                  · 4 exakt · 3 Abstand · 2 Tendenz
                </p>
              </article>
              <div className={styles.statRow}>
                <StatCard
                  title="Exaktes Ergebnis"
                  stats={history.season_stats}
                  field="exact"
                />
                <StatCard
                  title="Tendenz (Sieger)"
                  stats={history.season_stats}
                  field="tendency"
                />
                <StatCard
                  title="Torabstand"
                  stats={history.season_stats}
                  field="margin"
                />
              </div>
              {history.baseline_comparison && (
                <BaselineComparisonPanel data={history.baseline_comparison} />
              )}
              <div className={styles.sideTail} aria-hidden />
            </aside>
          </>
        )}
      </main>
    </>
  );
}
