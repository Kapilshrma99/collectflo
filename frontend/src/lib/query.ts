import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useToast } from '../components/toastContext';
import { api, apiAll, apiPage, type RequestOptions } from './api';

type Query = RequestOptions['query'];

export function useItem<T>(path: string, query?: Query, enabled = true) {
  return useQuery({
    queryKey: [path, query ?? {}],
    queryFn: ({ signal }) => api<T>(path, { query, signal }),
    enabled,
  });
}

export function useList<T>(path: string, query?: Query, enabled = true) {
  return useQuery({
    queryKey: [path, 'page', query ?? {}],
    queryFn: ({ signal }) => apiPage<T>(path, { query, signal }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useAll<T>(path: string, query?: Query, enabled = true) {
  return useQuery({
    queryKey: [path, 'all', query ?? {}],
    queryFn: ({ signal }) => apiAll<T>(path, query, signal),
    enabled,
  });
}

/**
 * A write. Balances, statuses and history depend on each other, so every cached view is
 * refreshed afterwards rather than guessing which ones changed.
 */
export function useAction<TInput = void, TResult = unknown>(
  run: (input: TInput) => Promise<TResult>,
  { success, onDone }: { success?: string; onDone?: (result: TResult) => void } = {},
) {
  const client = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: run,
    onSuccess: (result) => {
      void client.invalidateQueries();
      if (success) toast.success(success);
      onDone?.(result);
    },
    onError: (error) => toast.error(error.message),
  });
}
