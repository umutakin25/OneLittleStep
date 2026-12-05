import type { Attempt } from '../api/types';

/** 13 Öğrencilerim: bir öğrenci bloğundaki "Son denemeler" yalnız o öğrencinin denemeleridir. */
export function attemptsForStudent(attempts: Attempt[], studentId: string): Attempt[] {
  return attempts.filter((a) => a.student_id === studentId);
}
