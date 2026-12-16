import {
  BarChart3,
  Bell,
  FileText,
  Handshake,
  LayoutDashboard,
  Menu,
  MessageSquareWarning,
  PhoneCall,
  Settings,
  UserRound,
  UsersRound,
  Users,
  Wallet,
  X,
} from 'lucide-react';
import { Suspense, useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { Skeleton } from '../components/states';
import { useToast } from '../components/toastContext';
import { Button } from '../components/ui';
import { useItem } from '../lib/query';
import { useAuth } from './authContext';

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, permission: 'reports:read' },
  { to: '/customers', label: 'Customers', icon: Users, permission: 'customers:read' },
  { to: '/invoices', label: 'Invoices', icon: FileText, permission: 'invoices:read' },
  { to: '/payments', label: 'Payments', icon: Wallet, permission: 'payments:read' },
  { to: '/disputes', label: 'Disputes', icon: MessageSquareWarning, permission: 'disputes:read' },
  { to: '/followups', label: 'Follow-ups', icon: PhoneCall, permission: 'followups:read' },
  { to: '/promises', label: 'Promises', icon: Handshake, permission: 'followups:read' },
  { to: '/reports', label: 'Reports', icon: BarChart3, permission: 'reports:read' },
  { to: '/team', label: 'Team', icon: UsersRound, permission: 'members:read' },
  { to: '/settings', label: 'Settings', icon: Settings, permission: null },
];

function NotificationBell() {
  const query = useUnread();
  const unread = query.data?.unread ?? 0;
  return (
    <Link
      to="/notifications"
      className="relative rounded p-1.5 hover:bg-navy-50"
      aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
    >
      <Bell className="size-5" aria-hidden />
      {unread > 0 && (
        <span className="absolute -top-1 -right-1 rounded-full bg-danger px-1 text-[11px] leading-4 text-white">
          {unread > 99 ? '99+' : unread}
        </span>
      )}
    </Link>
  );
}

function useUnread() {
  return useItem<{ unread: number }>('/notifications/unread-count');
}

export default function AppLayout() {
  const { me, membership, can, switchOrg, signOut } = useAuth();
  const [drawer, setDrawer] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const toast = useToast();
  const [seenPath, setSeenPath] = useState(location.pathname);
  const unread = useUnread();

  // Navigating closes the drawer.
  if (seenPath !== location.pathname) {
    setSeenPath(location.pathname);
    setDrawer(false);
  }

  // New notifications arrive from background jobs, so ask again now and then.
  const { refetch } = unread;
  useEffect(() => {
    const timer = setInterval(() => void refetch(), 60_000);
    return () => clearInterval(timer);
  }, [refetch]);

  useEffect(() => {
    if (!drawer) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setDrawer(false);
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [drawer]);

  return (
    <div className="min-h-screen lg:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-surface focus:p-2">
        Skip to content
      </a>
      {drawer && (
        <button
          type="button"
          aria-label="Close menu"
          className="fixed inset-0 z-30 bg-navy-900/40 lg:hidden"
          onClick={() => setDrawer(false)}
        />
      )}
      <aside
        className={`nav-dark fixed inset-y-0 left-0 z-40 w-56 shrink-0 overflow-y-auto bg-navy-900 text-white lg:sticky lg:top-0 lg:block lg:h-screen ${
          drawer ? 'block' : 'hidden'
        }`}
      >
        <div className="flex items-center justify-between px-4 py-3">
          <span className="text-base font-semibold">CollectFlow</span>
          <button type="button" className="lg:hidden" aria-label="Close menu" onClick={() => setDrawer(false)}>
            <X className="size-5" aria-hidden />
          </button>
        </div>
        <nav aria-label="Main">
          <ul>
            {NAV.filter((item) => !item.permission || can(item.permission)).map(({ to, label, icon: Icon }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  end={to === '/'}
                  onClick={() => setDrawer(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-2 px-4 py-2 ${isActive ? 'bg-navy-700 font-semibold' : 'hover:bg-navy-700/60'}`
                  }
                >
                  <Icon className="size-4" aria-hidden />
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex flex-wrap items-center gap-3 border-b border-border bg-surface px-4 py-2">
          <button type="button" className="p-1 lg:hidden" aria-label="Open menu" onClick={() => setDrawer(true)}>
            <Menu className="size-5" aria-hidden />
          </button>
          {me && me.memberships.length > 1 ? (
            <select
              aria-label="Organisation"
              className="h-8 max-w-60 rounded border border-border bg-surface px-2 font-medium"
              value={membership?.organization_id}
              onChange={(e) => {
                // Leave record pages first: their ids belong to the previous organisation.
                navigate('/');
                switchOrg(e.target.value);
              }}
            >
              {me.memberships.map((m) => (
                <option key={m.organization_id} value={m.organization_id}>
                  {m.organization_name}
                </option>
              ))}
            </select>
          ) : (
            <span className="font-medium">{membership?.organization_name}</span>
          )}
          <div className="ml-auto flex items-center gap-3">
            <NotificationBell />
            <Link to="/profile" className="flex items-center gap-1 rounded p-1 hover:bg-navy-50">
              <UserRound className="size-5" aria-hidden />
              <span className="hidden sm:inline">{me?.full_name}</span>
              <span className="sr-only sm:hidden">Your profile</span>
              <span className="hidden text-xs text-muted md:inline">({membership?.role_name})</span>
            </Link>
            <Button small onClick={() => void signOut().catch((e: Error) => toast.error(e.message))}>
              Sign out
            </Button>
          </div>
        </header>
        <main id="main" className="p-4 lg:p-6">
          <Suspense fallback={<Skeleton rows={8} />}>
            {/* Keyed so that switching organisation discards all page state. */}
            <Outlet key={membership?.organization_id} />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
