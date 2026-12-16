import { useState } from 'react';
import { z } from 'zod';
import { useAuth } from '../../app/authContext';
import { SchemaForm } from '../../components/SchemaForm';
import { PageHeader, Panel } from '../../components/ui';
import { api, changePassword } from '../../lib/api';
import { optional, password, required } from '../../lib/validation';

const profileSchema = z.object({ full_name: required(120), phone: optional(32) });
const passwordSchema = z
  .object({ current_password: z.string().min(1, 'Required'), new_password: password, confirm: z.string() })
  .refine((v) => v.new_password === v.confirm, { path: ['confirm'], message: 'The passwords do not match' });

export default function ProfilePage() {
  const { me, reload } = useAuth();
  // Remount the password form after success so the fields are cleared.
  const [changes, setChanges] = useState(0);
  if (!me) return null;
  return (
    <>
      <PageHeader title="Your profile" meta={me.email} />
      <div className="grid max-w-3xl gap-4 md:grid-cols-2">
        <Panel title="Details">
          <SchemaForm
            schema={profileSchema}
            columns={1}
            defaults={{ full_name: me.full_name, phone: me.phone ?? '' }}
            fields={[
              { name: 'full_name', label: 'Name', autoComplete: 'name' },
              { name: 'phone', label: 'Phone', autoComplete: 'tel' },
            ]}
            submitLabel="Save profile"
            success="Profile saved"
            onSubmit={async (v) => {
              await api('/auth/me', { method: 'PATCH', body: { full_name: v.full_name, phone: v.phone || null } });
              await reload();
            }}
          />
        </Panel>
        <Panel title="Change password">
          <p className="mb-3 text-muted">This signs you out on your other devices.</p>
          <SchemaForm
            key={changes}
            schema={passwordSchema}
            columns={1}
            defaults={{ current_password: '', new_password: '', confirm: '' }}
            fields={[
              {
                name: 'current_password',
                label: 'Current password',
                type: 'password',
                autoComplete: 'current-password',
              },
              { name: 'new_password', label: 'New password', type: 'password', autoComplete: 'new-password' },
              { name: 'confirm', label: 'Repeat new password', type: 'password', autoComplete: 'new-password' },
            ]}
            submitLabel="Change password"
            success="Password changed"
            onSubmit={async (v) => {
              await changePassword({ current_password: v.current_password, new_password: v.new_password });
              setChanges((n) => n + 1);
            }}
          />
        </Panel>
      </div>
    </>
  );
}
