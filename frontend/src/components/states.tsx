import type { UseQueryResult } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { ApiError } from '../lib/api';
import { Button } from './ui';

export function Skeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="space-y-2 p-4">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="h-5 animate-pulse rounded bg-navy-50" />
      ))}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-4 py-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mt-2 flex flex-col items-center gap-2 text-muted">{children}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const status = error instanceof ApiError ? error.status : 0;
  const message = error instanceof Error ? error.message : 'Something went wrong.';
  const title =
    status === 403 ? 'You do not have access to this' : status === 404 ? 'Not found' : 'Could not load this';
  return (
    <div role="alert" className="px-4 py-10 text-center">
      <p className="font-medium text-danger">{title}</p>
      <p className="mt-1 mb-3 text-muted">
        {status === 403 ? 'Ask an owner or admin of your organisation if you need it.' : message}
      </p>
      {onRetry && status !== 403 && status !== 404 && <Button onClick={onRetry}>Retry</Button>}
    </div>
  );
}

/** Loading, error and data for one query. */
export function Loaded<T>({
  query,
  rows,
  children,
}: {
  query: UseQueryResult<T>;
  rows?: number;
  children: (data: T) => ReactNode;
}) {
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (query.data !== undefined) return <>{children(query.data)}</>;
  return <Skeleton rows={rows} />;
}
