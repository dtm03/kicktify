import { BaselineComparisonPanel } from "./BaselineComparison";
import styles from "./page.module.css";
import type { BacktestData, Stats } from "./types";

function StatCard({
  title,
  stats,
  field,
}: {
  title: string;
  stats: Stats;
  field: "exact" | "tendency" | "margin";
}) {
  return (
    <article className={styles.statCard}>
      <div className={styles.statTitle}>{title}</div>
      <div className={styles.statPct}>{stats[`${field}_pct`]}%</div>
      <div className={styles.statSub}>
        {stats[field]}/{stats.total} Spiele
      </div>
    </article>
  );
}

export function SeasonSidebar({ history }: { history: BacktestData }) {
  const { season, generated_at, season_stats, baseline_comparison } = history;

  return (
    <aside className={styles.side}>
      <p className={styles.muted}>
        Saison {season}
        {generated_at &&
          ` · Stand ${new Date(generated_at).toLocaleString("de-DE")}`}
      </p>
      <article className={styles.pointsHero}>
        <div className={styles.pointsTitle}>Kicktipp-Punkte (Saison)</div>
        <div
          className={styles.pointsScore}
          aria-label={`${season_stats.kicktipp_points} von ${season_stats.kicktipp_points_max} Punkten`}
        >
          <span className={styles.pointsValue}>
            {season_stats.kicktipp_points}
          </span>
          <span className={styles.pointsSlash} aria-hidden>
            /
          </span>
          <span className={styles.pointsMax}>
            {season_stats.kicktipp_points_max}
          </span>
        </div>
        <p className={styles.pointsSub}>
          Ø {season_stats.kicktipp_points_avg} Punkte pro Spiel · 4 exakt · 3
          Abstand · 2 Tendenz
        </p>
      </article>
      <div className={styles.statRow}>
        <StatCard title="Exaktes Ergebnis" stats={season_stats} field="exact" />
        <StatCard
          title="Tendenz (Sieger)"
          stats={season_stats}
          field="tendency"
        />
        <StatCard title="Torabstand" stats={season_stats} field="margin" />
      </div>
      {baseline_comparison && (
        <BaselineComparisonPanel data={baseline_comparison} />
      )}
    </aside>
  );
}
