import { createContext, useContext } from 'react';
import type { Me, Membership } from '../lib/types';

export interface AuthValue {
  status: 'loading' | 'anon' | 'authed' | 'error';
  me: Me | null;
  membership: Membership | null;
  can: (permission: string) => boolean;
  signIn: (path: '/auth/login' | '/auth/register' | '/auth/accept-invitation', body: object) => Promise<void>;
  signOut: () => Promise<void>;
  /** Drop the local session after the server has already ended it. */
  forget: () => void;
  reload: (preferredOrg?: string) => Promise<void>;
  retry: () => Promise<void>;
  switchOrg: (id: string) => void;
}

export const AuthContext = createContext<AuthValue | null>(null);

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}
