import { Link, Navigate } from 'react-router-dom';
import { z } from 'zod';
import { useAuth } from '../../app/authContext';
import { SchemaForm } from '../../components/SchemaForm';
import { email, password, required } from '../../lib/validation';
import { AuthShell } from './AuthShell';

const schema = z.object({ full_name: required(120), email, password });

export default function RegisterPage() {
  const { status, signIn } = useAuth();
  if (status === 'authed') return <Navigate to="/" replace />;
  return (
    <AuthShell title="Create your account">
      <SchemaForm
        schema={schema}
        columns={1}
        defaults={{ full_name: '', email: '', password: '' }}
        fields={[
          { name: 'full_name', label: 'Your name', autoComplete: 'name' },
          { name: 'email', label: 'Work email', type: 'email', autoComplete: 'email' },
          {
            name: 'password',
            label: 'Password',
            type: 'password',
            autoComplete: 'new-password',
            hint: 'At least 10 characters',
          },
        ]}
        submitLabel="Create account"
        onSubmit={(v) => signIn('/auth/register', v)}
      />
      <p className="mt-4">
        <Link className="link" to="/login">
          I already have an account
        </Link>
      </p>
    </AuthShell>
  );
}
