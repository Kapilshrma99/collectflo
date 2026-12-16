import { lazy, Suspense, type ComponentType, type ReactNode } from 'react';
import { Route, Routes } from 'react-router-dom';
import { EmptyState, Skeleton } from '../components/states';
import { ButtonLink } from '../components/ui';
import AppLayout from './AppLayout';
import { useAuth } from './authContext';
import { RequireAuth, RequirePermission } from './guards';

const Login = lazy(() => import('../features/auth/LoginPage'));
const Register = lazy(() => import('../features/auth/RegisterPage'));
const Forgot = lazy(() => import('../features/auth/ForgotPasswordPage'));
const Reset = lazy(() =>
  import('../features/auth/SetPasswordPages').then((m) => ({ default: m.ResetPasswordPage })),
);
const Accept = lazy(() =>
  import('../features/auth/SetPasswordPages').then((m) => ({ default: m.AcceptInvitationPage })),
);
const OrgSetup = lazy(() => import('../features/org/OrgSetupPage'));

const Dashboard = lazy(() => import('../features/dashboard/DashboardPage'));
const Customers = lazy(() => import('../features/customers/CustomersPage'));
const CustomerDetail = lazy(() => import('../features/customers/CustomerDetailPage'));
const Invoices = lazy(() => import('../features/invoices/InvoicesPage'));
const InvoiceDetail = lazy(() => import('../features/invoices/InvoiceDetailPage'));
const InvoiceForm = lazy(() => import('../features/invoices/InvoiceFormPage'));
const Import = lazy(() => import('../features/invoices/ImportPage'));
const Payments = lazy(() => import('../features/payments/PaymentsPage'));
const RecordPayment = lazy(() => import('../features/payments/RecordPaymentPage'));
const Disputes = lazy(() => import('../features/disputes/DisputesPage'));
const DisputeDetail = lazy(() => import('../features/disputes/DisputeDetailPage'));
const Followups = lazy(() => import('../features/followups/FollowupsPage'));
const Promises = lazy(() => import('../features/promises/PromisesPage'));
const Reports = lazy(() => import('../features/reports/ReportsPage'));
const Notifications = lazy(() => import('../features/notifications/NotificationsPage'));
const Team = lazy(() => import('../features/team/TeamPage'));
const Settings = lazy(() => import('../features/org/SettingsPage'));
const Profile = lazy(() => import('../features/profile/ProfilePage'));

const PAGES: [path: string, Page: ComponentType, permission: string | null][] = [
  ['/customers', Customers, 'customers:read'],
  ['/customers/:id', CustomerDetail, 'customers:read'],
  ['/invoices', Invoices, 'invoices:read'],
  ['/invoices/new', InvoiceForm, 'invoices:write'],
  ['/invoices/import', Import, 'invoices:write'],
  ['/invoices/:id', InvoiceDetail, 'invoices:read'],
  ['/invoices/:id/edit', InvoiceForm, 'invoices:write'],
  ['/payments', Payments, 'payments:read'],
  ['/payments/new', RecordPayment, 'payments:write'],
  ['/disputes', Disputes, 'disputes:read'],
  ['/disputes/:id', DisputeDetail, 'disputes:read'],
  ['/followups', Followups, 'followups:read'],
  ['/promises', Promises, 'followups:read'],
  ['/reports', Reports, 'reports:read'],
  ['/team', Team, 'members:read'],
  ['/notifications', Notifications, null],
  ['/settings', Settings, null],
  ['/profile', Profile, null],
];

/** Signed in but not yet part of any organisation: set one up first. */
function Workspace() {
  const { me } = useAuth();
  return me && me.memberships.length === 0 ? <OrgSetup /> : <AppLayout />;
}

const guard = (permission: string | null, element: ReactNode) =>
  permission ? <RequirePermission permission={permission}>{element}</RequirePermission> : element;

export default function App() {
  return (
    <Suspense fallback={<Skeleton rows={8} />}>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<Forgot />} />
        <Route path="/reset-password" element={<Reset />} />
        <Route path="/accept-invitation" element={<Accept />} />
        <Route
          element={
            <RequireAuth>
              <Workspace />
            </RequireAuth>
          }
        >
          <Route index element={guard('reports:read', <Dashboard />)} />
          {PAGES.map(([path, Page, permission]) => (
            <Route key={path} path={path} element={guard(permission, <Page />)} />
          ))}
          <Route
            path="*"
            element={
              <EmptyState title="Page not found">
                <ButtonLink to="/">Go to the dashboard</ButtonLink>
              </EmptyState>
            }
          />
        </Route>
      </Routes>
    </Suspense>
  );
}
