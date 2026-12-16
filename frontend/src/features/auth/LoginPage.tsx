import { Link, Navigate, useLocation } from 'react-router-dom';
import { z } from 'zod';
import { useAuth } from '../../app/authContext';
import { SchemaForm } from '../../components/SchemaForm';
import { email } from '../../lib/validation';
import { AuthShell } from './AuthShell';

const schema = z.object({ email, password: z.string().min(1, 'Required') });

export default function LoginPage() {
  const { status, signIn } = useAuth();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? '/';
  if (status === 'authed') return <Navigate to={from} replace />;
  return (
    <AuthShell title="Sign in">
      <SchemaForm
        schema={schema}
        columns={1}
        defaults={{ email: '', password: '' }}
        fields={[
          { name: 'email', label: 'Email', type: 'email', autoComplete: 'email' },
          { name: 'password', label: 'Password', type: 'password', autoComplete: 'current-password' },
        ]}
        submitLabel="Sign in"
        onSubmit={(v) => signIn('/auth/login', v)}
      />
      <p className="mt-4 flex justify-between">
        <Link className="link" to="/forgot-password">
          Forgot password?
        </Link>
        <Link className="link" to="/register">
          Create an account
        </Link>
      </p>
    </AuthShell>
  );
}

