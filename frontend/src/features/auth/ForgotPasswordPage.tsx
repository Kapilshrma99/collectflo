import { useState } from 'react';
import { Link } from 'react-router-dom';
import { z } from 'zod';
import { SchemaForm } from '../../components/SchemaForm';
import { api } from '../../lib/api';
import { email } from '../../lib/validation';
import { AuthShell } from './AuthShell';

const schema = z.object({ email });

export default function ForgotPasswordPage() {
  const [message, setMessage] = useState('');
  return (
    <AuthShell title="Reset your password">
      {message ? (
        <p role="status">{message}</p>
      ) : (
        <SchemaForm
          schema={schema}
          columns={1}
          defaults={{ email: '' }}
          fields={[{ name: 'email', label: 'Email', type: 'email', autoComplete: 'email' }]}
          submitLabel="Send reset link"
          onSubmit={async (v) => {
            const result = await api<{ message: string }>('/auth/forgot-password', { method: 'POST', body: v });
            setMessage(result.message);
          }}
        />
      )}
      <p className="mt-4">
        <Link className="link" to="/login">
          Back to sign in
        </Link>
      </p>
    </AuthShell>
  );
}
