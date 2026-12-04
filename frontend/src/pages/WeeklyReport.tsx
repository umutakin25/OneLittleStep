import { BackButton } from '../components/Nav';
import { WeekReportCard } from '../components/Report';
import { Button, ErrorText, Loading } from '../components/ui';
import { useParentHome } from './ParentHome';

export default function WeeklyReportPage() {
  const { home, error, reload } = useParentHome();
  return (
    <main className="page">
      <BackButton fallback="/ebeveyn" />
      <h1>Öğretmene giden haftalık rapor</h1>
      {error && (
        <>
          <ErrorText>{error}</ErrorText>
          <Button onClick={reload}>Yeniden dene</Button>
        </>
      )}
      {!home && !error && <Loading />}
      {home && (
        <>
          <p className="muted">
            {home.student.label} · {home.teacher_name}
          </p>
          <WeekReportCard report={home.week_report} headingLevel={2} />
        </>
      )}
    </main>
  );
}
