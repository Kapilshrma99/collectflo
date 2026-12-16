import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  api,
  clearSession,
  endSession,
  refreshSession,
  setOrganization,
  setSessionListener,
  startSession,
} from '../lib/api';
import type { Me } from '../lib/types';
import { AuthContext, type AuthValue } from './authContext';

const ORG_KEY = 'cf_org';

function readStoredOrg() {
  try {
    return localStorage.getItem(ORG_KEY);
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [status, setStatus] = useState<AuthValue['status']>('loading');
  const [me, setMe] = useState<Me | null>(null);
  const [orgId, setOrgId] = useState<string | null>(null);
  const orgRef = useRef<string | null>(null);

  const selectOrg = useCallback((id: string | null) => {
    orgRef.current = id;
    setOrganization(id);
    setOrgId(id);
    try {
      if (id) localStorage.setItem(ORG_KEY, id);
    } catch {
      // Storage may be blocked; the choice then lasts for this visit only.
    }
  }, []);

  const signedOut = useCallback(() => {
    clearSession();
    client.clear();
    orgRef.current = null;
    setOrgId(null);
    setMe(null);
    setStatus('anon');
  }, [client]);

  const reload = useCallback(
    async (preferredOrg?: string) => {
      const next = await api<Me>('/auth/me');
      const wanted = preferredOrg ?? orgRef.current ?? readStoredOrg();
      const match = next.memberships.find((m) => m.organization_id === wanted) ?? next.memberships[0];
      if (orgRef.current && orgRef.current !== (match?.organization_id ?? null)) client.clear();
      selectOrg(match?.organization_id ?? null);
      setMe(next);
      setStatus('authed');
    },
    [client, selectOrg],
  );

  const restore = useCallback(async () => {
    try {
      if (await refreshSession()) await reload();
      else signedOut();
    } catch {
      setStatus('error');
    }
  }, [reload, signedOut]);

  useEffect(() => {
    setSessionListener((reason) => {
      if (reason === 'lost') signedOut();
      else {
        client.clear();
        void reload();
      }
    });
  }, [client, reload, signedOut]);

  useEffect(() => {
    // Safe under StrictMode's double effect: refresh is single-flight.
    void restore();
  }, [restore]);

  const value = useMemo<AuthValue>(() => {
    const membership = me?.memberships.find((m) => m.organization_id === orgId) ?? null;
    return {
      status,
      me,
      membership,
      can: (permission) => membership?.permissions.includes(permission) ?? false,
      signIn: async (path, body) => {
        await startSession(path, body);
        client.clear();
        orgRef.current = null;
        await reload();
      },
      signOut: async () => {
        await endSession();
        signedOut();
      },
      forget: signedOut,
      reload,
      retry: async () => {
        setStatus('loading');
        await restore();
      },
      switchOrg: (id) => {
        client.clear();
        selectOrg(id);
      },
    };
  }, [status, me, orgId, client, reload, restore, signedOut, selectOrg]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
