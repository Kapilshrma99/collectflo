import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { ErrorState, Skeleton } from '../components/states';
import { ApiError } from '../lib/api';
import { useAuth } from './authContext';

export function RequireAuth({ children }: { children: ReactNode }) {
  const { status, retry } = useAuth();
  const location = useLocation();
  if (status === 'loading') return <Skeleton rows={8} />;
  if (status === 'error')
    return (
      <ErrorState error={new Error('Cannot reach the server to restore your session.')} onRetry={() => void retry()} />
    );
  if (status === 'anon')
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return <>{children}</>;
}

export function RequirePermission({ permission, children }: { permission: string; children: ReactNode }) {
  const { can } = useAuth();
  if (!can(permission))
    return <ErrorState error={new ApiError(403, 'forbidden', 'Your role does not allow this.')} />;
  return <>{children}</>;
}
