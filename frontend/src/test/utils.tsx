import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import { AuthContext, type AuthValue } from '../app/authContext';
import { ToastProvider } from '../components/Toast';

export function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}
export const data = (value: unknown, status = 200) => json({ data: value }, status);
export const page = (rows: unknown[]) =>
  json({ data: rows, meta: { page: 1, page_size: 25, total: rows.length } });
export const failure = (status: number, code: string, message: string, details: unknown = null) =>
  json({ error: { code, message, details } }, status);

export interface Call {
  method: string;
  path: string;
  headers: Record<string, string>;
  body: unknown;
}

/** Replaces fetch with a handler and records every call. */
export function mockFetch(handler: (call: Call) => Response | Promise<Response>) {
  const calls: Call[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const call: Call = {
        method: init.method ?? 'GET',
        path: url.replace('/api/v1', ''),
        headers: (init.headers ?? {}) as Record<string, string>,
        body: typeof init.body === 'string' ? (JSON.parse(init.body) as unknown) : init.body,
      };
      calls.push(call);
      return handler(call);
    }),
  );
  return calls;
}

export function authValue(permissions: string[]): AuthValue {
  const membership = {
    organization_id: 'org-1',
    organization_name: 'Alpha Electricals',
    role: 'owner',
    role_name: 'Owner',
    permissions,
  };
  return {
    status: 'authed',
    me: { id: 'u1', email: 'a@example.com', full_name: 'Asha', phone: null, memberships: [membership] },
    membership,
    can: (p) => permissions.includes(p),
    signIn: async () => {},
    signOut: async () => {},
    forget: () => {},
    reload: async () => {},
    retry: async () => {},
    switchOrg: () => {},
  };
}

export function renderApp(ui: ReactNode, { permissions = [] as string[], url = '/' } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[url]}>
          <AuthContext.Provider value={authValue(permissions)}>{ui}</AuthContext.Provider>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}
