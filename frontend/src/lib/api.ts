/** The only place that talks HTTP. The access token lives in memory, never in storage. */
import type { Paged, Session } from './types';

const BASE = '/api/v1';
const LOCK = 'collectflow-session';

export interface FieldError {
  field: string;
  message: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: FieldError[];

  constructor(status: number, code: string, message: string, details: FieldError[] = []) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let accessToken: string | null = null;
let organizationId: string | null = null;
let userId: string | null = null;
let refreshInFlight: Promise<boolean> | null = null;
let onSessionChange: (reason: 'lost' | 'switched') => void = () => {};

export function setOrganization(id: string | null) {
  organizationId = id;
}
export function setSessionListener(listener: (reason: 'lost' | 'switched') => void) {
  onSessionChange = listener;
}
function adopt(session: Session) {
  accessToken = session.access_token;
  userId = session.user.id;
}
export function clearSession() {
  accessToken = null;
  organizationId = null;
  userId = null;
}

/**
 * Serialises everything that reads or writes the refresh cookie across tabs. Refresh tokens rotate
 * and re-using one revokes the session, so two tabs must never refresh with the same cookie.
 */
async function withSessionLock<T>(task: () => Promise<T>): Promise<T> {
  if (typeof navigator !== 'undefined' && navigator.locks) {
    return (await navigator.locks.request(LOCK, task)) as T;
  }
  return task();
}

async function toApiError(response: Response): Promise<ApiError> {
  let code = 'http_error';
  let message = `Request failed (${response.status}).`;
  let details: FieldError[] = [];
  try {
    const body = (await response.json()) as {
      error?: { code?: string; message?: string; details?: unknown };
    };
    if (body.error) {
      code = body.error.code ?? code;
      message = body.error.message ?? message;
      if (Array.isArray(body.error.details)) details = body.error.details as FieldError[];
    }
  } catch {
    if (response.status >= 502) message = 'The server is unavailable. Please try again shortly.';
  }
  return new ApiError(response.status, code, message, details);
}

async function send(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, { ...init, credentials: 'same-origin' });
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') throw error;
    throw new ApiError(0, 'network_error', 'Cannot reach the server. Check your connection.');
  }
}

/** For endpoints that read or set the refresh cookie. Callers hold the session lock. */
async function cookieCall<T>(path: string, body?: object, bearer?: string | null): Promise<T> {
  const headers: Record<string, string> = { 'X-CollectFlow-Client': 'web' };
  if (body) headers['Content-Type'] = 'application/json';
  if (bearer) headers.Authorization = `Bearer ${bearer}`;
  const response = await send(`${BASE}${path}`, {
    method: 'POST',
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw await toApiError(response);
  return ((await response.json()) as { data: T }).data;
}

async function doRefresh(): Promise<boolean> {
  let session: Session;
  try {
    session = await cookieCall<Session>('/auth/refresh');
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
      accessToken = null;
      return false;
    }
    throw error;
  }
  // Another tab may have signed in as somebody else: nothing cached here may be reused.
  const switched = userId !== null && userId !== session.user.id;
  adopt(session);
  if (switched) onSessionChange('switched');
  return true;
}

/** Single-flight within the tab, serialised across tabs. Resolves false when signed out. */
export function refreshSession(): Promise<boolean> {
  refreshInFlight ??= withSessionLock(doRefresh).finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

export function buildUrl(path: string, query?: RequestOptions['query']) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== '') params.set(key, String(value));
  }
  const text = params.toString();
  return `${BASE}${path}${text ? `?${text}` : ''}`;
}

async function authorised(path: string, options: RequestOptions): Promise<Response> {
  const attempt = () => {
    const headers: Record<string, string> = { 'X-CollectFlow-Client': 'web', ...options.headers };
    if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
    if (organizationId) headers['X-Organization-Id'] = organizationId;
    let body: BodyInit | undefined;
    if (options.body instanceof FormData) body = options.body;
    else if (options.body !== undefined) {
      body = JSON.stringify(options.body);
      headers['Content-Type'] = 'application/json';
    }
    return send(buildUrl(path, options.query), {
      method: options.method ?? 'GET',
      headers,
      body,
      signal: options.signal,
    });
  };

  const tokenUsed = accessToken;
  let response = await attempt();
  if (response.status === 401) {
    // If another request already refreshed, just retry with the newer token.
    const renewed = accessToken !== null && accessToken !== tokenUsed ? true : await refreshSession();
    if (renewed) response = await attempt();
    if (response.status === 401) {
      clearSession();
      onSessionChange('lost');
    }
  }
  if (!response.ok) throw await toApiError(response);
  return response;
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await authorised(path, options);
  return ((await response.json()) as { data: T }).data;
}

export async function apiPage<T>(path: string, options: RequestOptions = {}): Promise<Paged<T>> {
  const response = await authorised(path, options);
  return (await response.json()) as Paged<T>;
}

/** Every page of a list, for pickers and allocation where a partial list would be wrong. */
export async function apiAll<T>(path: string, query: RequestOptions['query'] = {}, signal?: AbortSignal) {
  const rows: T[] = [];
  for (let page = 1; ; page += 1) {
    const result = await apiPage<T>(path, { query: { ...query, page, page_size: 100 }, signal });
    rows.push(...result.data);
    if (result.data.length === 0 || rows.length >= result.meta.total) return rows;
  }
}

export async function apiBlob(path: string, query?: RequestOptions['query']) {
  const response = await authorised(path, { query });
  const match = /filename="?([^";]+)"?/.exec(response.headers.get('Content-Disposition') ?? '');
  return { blob: await response.blob(), filename: match?.[1] ?? null };
}

/** Sign-in style endpoints: no bearer token, no retry, and they set the refresh cookie. */
export function startSession(
  path: '/auth/login' | '/auth/register' | '/auth/accept-invitation',
  body: object,
) {
  return withSessionLock(async () => {
    const session = await cookieCall<Session>(path, body);
    clearSession();
    adopt(session);
    return session;
  });
}

export async function changePassword(body: object) {
  // A fresh token first: this call does not use the 401 retry path.
  await refreshSession();
  return withSessionLock(async () => {
    adopt(await cookieCall<Session>('/auth/change-password', body, accessToken));
  });
}

export function endSession() {
  return withSessionLock(async () => {
    await cookieCall('/auth/logout');
    clearSession();
  });
}
