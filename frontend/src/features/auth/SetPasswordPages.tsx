import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { z } from 'zod';
import { useAuth } from '../../app/authContext';
import { FormError } from '../../components/Field';
import { SchemaForm } from '../../components/SchemaForm';
import { api } from '../../lib/api';
import { password } from '../../lib/validation';
import { AuthShell } from './AuthShell';

const schema = z
  .object({ password, confirm: z.string() })
  .refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'The passwords do not match' });

function PasswordForm({
  submitLabel,
  label = 'New password',
  onSubmit,
}: {
  submitLabel: string;
  label?: string;
  onSubmit: (p: string) => Promise<void>;
}) {
  return (
    <SchemaForm
      schema={schema}
      columns={1}
      defaults={{ password: '', confirm: '' }}
      fields={[
        {
          name: 'password',
          label,
          type: 'password',
          autoComplete: 'new-password',
          hint: 'At least 10 characters',
        },
        { name: 'confirm', label: 'Repeat password', type: 'password', autoComplete: 'new-password' },
      ]}
      submitLabel={submitLabel}
      onSubmit={(v) => onSubmit(v.password)}
    />
  );
}

const MISSING = 'This link is incomplete. Open the full link you were sent.';

export function ResetPasswordPage() {
  const token = useSearchParams()[0].get('token');
  const { forget } = useAuth();
  const [done, setDone] = useState('');
  return (
    <AuthShell title="Choose a new password">
      {done ? (
        <p role="status">{done}</p>
      ) : token ? (
        <PasswordForm
          submitLabel="Set password"
          onSubmit={async (value) => {
            const result = await api<{ message: string }>('/auth/reset-password', {
              method: 'POST',
              body: { token, password: value },
            });
            forget();
            setDone(result.message);
          }}
        />
      ) : (
        <FormError message={MISSING} />
      )}
      <p className="mt-4">
        <Link className="link" to="/login">
          Go to sign in
        </Link>
      </p>
    </AuthShell>
  );
}

export function AcceptInvitationPage() {
  const token = useSearchParams()[0].get('token');
  const { signIn } = useAuth();
  const navigate = useNavigate();
  return (
    <AuthShell title="Join your team">
      <p className="mb-3 text-muted">
        Choose your password to accept. If you already have a CollectFlow account, this replaces its password.
      </p>
      {token ? (
        <PasswordForm
          label="Choose your password"
          submitLabel="Accept and sign in"
          onSubmit={async (value) => {
            await signIn('/auth/accept-invitation', { token, password: value });
            navigate('/', { replace: true });
          }}
        />
      ) : (
        <FormError message={MISSING} />
      )}
      <p className="mt-4">
        <Link className="link" to="/login">
          Go to sign in
        </Link>
      </p>
    </AuthShell>
  );
}
