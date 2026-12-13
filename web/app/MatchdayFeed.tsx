import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import styles from "./page.module.css";
import type { LivePrediction, PlayedMatchday } from "./types";

const NEXT_KEYS = ["ArrowDown", "ArrowRight", "PageDown"];
const PREVIOUS_KEYS = ["ArrowUp", "ArrowLeft", "PageUp"];

function nearestPaneIndex(feed: HTMLElement) {
  const distances = Array.from(
    feed.querySelectorAll<HTMLElement>("article"),
    (pane) => Math.abs(pane.offsetTop - feed.scrollTop),
  );
  return distances.indexOf(Math.min(...distances));
}

function MatchdayPane({
  matchday,
  className = "",
  children,
}: {
  matchday: number;
  className?: string;
  children: ReactNode;
}) {
  return (
    <article className={`${styles.matchdayPane} ${className}`}>
      <span className={styles.mdNum} aria-hidden="true">
        {String(matchday).padStart(2, "0")}
      </span>
      {children}
    </article>
  );
}

function PredictedPane({
  matchday,
  matches,
}: {
  matchday: number;
  matches: LivePrediction["matches"];
}) {
  return (
    <MatchdayPane
      matchday={matchday}
      className={styles.matchdayPanePredicted}
    >
      <div className={styles.slideBody}>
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
              <tr key={`${m.home}-${m.kickoff}`}>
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
    </MatchdayPane>
  );
}

function PlayedPane({ matchday, stats, matches }: PlayedMatchday) {
  return (
    <MatchdayPane matchday={matchday}>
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
      <div className={styles.slideBody}>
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
    </MatchdayPane>
  );
}

function RailButton({
  matchday,
  isActive,
  isPredicted,
  onSelect,
}: {
  matchday: number;
  isActive: boolean;
  isPredicted: boolean;
  onSelect: () => void;
}) {
  const className = [
    styles.railBtn,
    isPredicted && styles.railPredicted,
    isActive && styles.railActive,
    isPredicted && isActive && styles.railActivePredicted,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      type="button"
      className={className}
      aria-current={isActive}
      onClick={onSelect}
      title={isPredicted ? "Vorhersage (noch keine Ergebnisse)" : undefined}
    >
      {matchday}
    </button>
  );
}

export function MatchdayFeed({
  matchdays,
  prediction,
}: {
  matchdays: PlayedMatchday[];
  prediction: LivePrediction | null;
}) {
  const [activeIndex, setActiveIndex] = useState(0);
  const railRef = useRef<HTMLElement>(null);
  const feedRef = useRef<HTMLDivElement>(null);

  const predictedMatchday = prediction?.matches.length
    ? prediction.matchday
    : null;
  const played = matchdays
    .filter(({ matchday }) => matchday !== predictedMatchday)
    .sort((a, b) => b.matchday - a.matchday);
  const railMatchdays = played.map(({ matchday }) => matchday);
  if (predictedMatchday) railMatchdays.unshift(predictedMatchday);

  useEffect(() => {
    feedRef.current?.scrollTo({ top: 0 });
  }, [prediction]);

  useEffect(() => {
    const rail = railRef.current;
    const button = rail?.querySelectorAll("button")[activeIndex];
    if (!rail || !button) return;
    rail.scrollTo({
      top: button.offsetTop - (rail.clientHeight - button.clientHeight) / 2,
      left: button.offsetLeft - (rail.clientWidth - button.clientWidth) / 2,
    });
  }, [activeIndex]);

  const scrollToPane = (index: number) => {
    const feed = feedRef.current;
    const pane = feed?.querySelectorAll("article")[index];
    if (pane) feed.scrollTo({ top: pane.offsetTop });
  };

  const handleKeyDown = (event: KeyboardEvent) => {
    const isNext = NEXT_KEYS.includes(event.key);
    if (!isNext && !PREVIOUS_KEYS.includes(event.key)) return;
    event.preventDefault();
    scrollToPane(activeIndex + (isNext ? 1 : -1));
  };

  return (
    <section className={styles.stage} onKeyDown={handleKeyDown}>
      <nav className={styles.rail} ref={railRef} aria-label="Spieltage">
        {railMatchdays.map((matchday, index) => (
          <RailButton
            key={matchday}
            matchday={matchday}
            isActive={index === activeIndex}
            isPredicted={matchday === predictedMatchday}
            onSelect={() => scrollToPane(index)}
          />
        ))}
      </nav>
      <div
        className={styles.feed}
        ref={feedRef}
        tabIndex={0}
        role="region"
        aria-label="Spieltag-Details"
        onScroll={(event) =>
          setActiveIndex(nearestPaneIndex(event.currentTarget))
        }
      >
        {prediction && predictedMatchday && (
          <PredictedPane
            matchday={predictedMatchday}
            matches={prediction.matches}
          />
        )}
        {played.map((block) => (
          <PlayedPane key={block.matchday} {...block} />
        ))}
      </div>
    </section>
  );
}
