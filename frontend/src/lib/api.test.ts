import { api, ApiError, refreshSession, setOrganization, setSessionListener, startSession } from './api';
import { data, failure, mockFetch } from '../test/utils';

const session = (token: string) => data({ access_token: token, user: { id: 'u1' } });

describe('API client', () => {
  it('shares one refresh between concurrent callers, inside the cross-tab lock', async () => {
    const request = vi.fn((_name: string, task: () => Promise<unknown>) => task());
    vi.stubGlobal('navigator', { locks: { request } });
    const calls = mockFetch(() => session('t1'));

    const results = await Promise.all([refreshSession(), refreshSession(), refreshSession()]);

    expect(results).toEqual([true, true, true]);
    expect(calls).toHaveLength(1);
    expect(request).toHaveBeenCalledTimes(1);
    expect(calls[0]?.headers['X-CollectFlow-Client']).toBe('web');
  });

  it('refreshes once when several requests get 401, then retries them with the new token', async () => {
    const calls = mockFetch(({ path, headers }) => {
      if (path === '/auth/login') return session('old');
      if (path === '/auth/refresh') return session('new');
      return headers.Authorization === 'Bearer new' ? data('ok') : failure(401, 'unauthorized', 'Please sign in.');
    });
    await startSession('/auth/login', {});
    setOrganization('org-9');

    await expect(Promise.all([api('/a'), api('/b'), api('/c')])).resolves.toEqual(['ok', 'ok', 'ok']);

    expect(calls.filter((c) => c.path === '/auth/refresh')).toHaveLength(1);
    expect(calls.at(-1)?.headers['X-Organization-Id']).toBe('org-9');
  });

  it('reports a lost session when the refresh is refused', async () => {
    const listener = vi.fn();
    setSessionListener(listener);
    mockFetch(() => failure(401, 'unauthorized', 'Please sign in.'));

    await expect(api('/customers')).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledWith('lost');
    setSessionListener(() => {});
  });

  it('maps the error envelope, including field details', async () => {
    mockFetch(() =>
      failure(422, 'validation_error', 'Please correct the highlighted fields.', [
        { field: 'amount', message: 'Too small' },
      ]),
    );
    const error = await api('/payments', { method: 'POST', body: {} }).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: 'validation_error',
      details: [{ field: 'amount', message: 'Too small' }],
    });
  });

  it('turns network failures and non-JSON errors into readable messages', async () => {
    mockFetch(() => {
      throw new TypeError('failed');
    });
    await expect(api('/x')).rejects.toMatchObject({ status: 0, code: 'network_error' });
    mockFetch(() => new Response('<html>', { status: 502 }));
    await expect(api('/x')).rejects.toMatchObject({ status: 502, message: expect.stringContaining('unavailable') });
  });
});
