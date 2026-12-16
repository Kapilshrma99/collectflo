import type { FieldValues, Path, UseFormSetError } from 'react-hook-form';
import { ApiError } from '../lib/api';

/**
 * Puts server validation errors on their fields. Returns the message for the form as a whole,
 * which also covers errors that do not belong to a field on screen.
 */
export function applyServerErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: readonly string[],
): string {
  if (!(error instanceof ApiError)) return 'Something went wrong. Please try again.';
  const unplaced: string[] = [];
  for (const detail of error.details) {
    if (fields.includes(detail.field)) setError(detail.field as Path<T>, { message: detail.message });
    else unplaced.push(detail.field ? `${detail.field}: ${detail.message}` : detail.message);
  }
  return unplaced.length ? unplaced.join('; ') : error.message;
}
