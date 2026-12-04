import type { WeekReport } from '../api/types';
import { formatDateTime, formatDay } from '../lib/labels';
import { Pill } from './ui';

export function OutcomeCounters({ report, compact }: { report: WeekReport; compact?: boolean }) {
  const o = report.outcomes;
  return (
    <div className={`counters${compact ? ' counters-compact' : ''}`}>
      <div className="counter counter-independent">
        <strong>{o.independent}</strong>
        <span>Tamamen kendi yaptı</span>
      </div>
      <div className="counter counter-assisted">
        <strong>{o.assisted}</strong>
        <span>Yardımla yaptı</span>
      </div>
      <div className="counter counter-not-done">
        <strong>{o.not_done}</strong>
        <span>Yapamadı</span>
      </div>
      {o.unclear > 0 && <p className="unclear-count">İncelenemedi: {o.unclear}</p>}
    </div>
  );
}

export function ObservationPills({ report }: { report: WeekReport }) {
  if (report.top_observations.length === 0) return null;
  return (
    <ul className="pill-row" aria-label="En sık gözlemler">
      {report.top_observations.map((o) => (
        <li key={o.code}>
          <Pill>
            {o.label} · {o.count}
          </Pill>
        </li>
      ))}
    </ul>
  );
}

/** Öğretmenin gördüğü haftalık rapor. Veli tarafındaki "haftalık rapor" alt sayfası da bunu kullanır. */
export function WeekReportCard({ report, headingLevel = 3 }: { report: WeekReport; headingLevel?: 2 | 3 }) {
  const H = headingLevel === 2 ? 'h2' : 'h3';
  return (
    <section className="report-card" aria-label="Bu haftanın raporu">
      <div className="report-strip">
        <H>Bu haftanın raporu</H>
        <span>{formatDay(report.week_start)} haftası</span>
      </div>
      <div className="report-body">
        <p className="report-total">
          <strong>{report.total}</strong> etkinlik
        </p>
        <OutcomeCounters report={report} compact />
        {report.by_goal.length > 0 && (
          <div className="table-wrap">
            <table className="goal-table">
              <caption className="visually-hidden">Hedef bazında sonuçlar</caption>
              <thead>
                <tr>
                  <th scope="col">Hedef</th>
                  <th scope="col">Toplam</th>
                  <th scope="col">Kendi</th>
                  <th scope="col">Yardımla</th>
                  <th scope="col">Yapamadı</th>
                </tr>
              </thead>
              <tbody>
                {report.by_goal.map((g) => (
                  <tr key={g.goal_id}>
                    <th scope="row">{g.goal_title}</th>
                    <td>{g.total}</td>
                    <td>{g.independent}</td>
                    <td>{g.assisted}</td>
                    <td>{g.not_done}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {report.top_observations.length > 0 && (
          <>
            <h4 className="mini-heading">En sık gözlemler</h4>
            <ObservationPills report={report} />
          </>
        )}
        {report.last_activity_at && <p className="muted small">Son etkinlik: {formatDateTime(report.last_activity_at)}</p>}
      </div>
    </section>
  );
}
