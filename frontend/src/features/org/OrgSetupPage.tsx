import { useAuth } from '../../app/authContext';
import { SchemaForm } from '../../components/SchemaForm';
import { Button } from '../../components/ui';
import { api } from '../../lib/api';
import type { Organization } from '../../lib/types';
import { blanksToNull } from '../../lib/validation';
import { orgDefaults, orgFields, orgSchema } from './orgForm';

export default function OrgSetupPage() {
  const { me, reload, signOut } = useAuth();
  return (
    <main className="mx-auto max-w-xl px-4 py-10">
      <div className="mb-4 flex items-center justify-between gap-2">
        <h1 className="text-xl font-semibold">Set up your organisation</h1>
        <Button variant="ghost" onClick={() => void signOut()}>
          Sign out
        </Button>
      </div>
      <p className="mb-3 text-muted">
        Signed in as {me?.email}. You will be its owner. Expecting to join an existing team? Ask them for an
        invitation link instead.
      </p>
      <div className="rounded border border-border bg-surface p-4">
        <SchemaForm
          schema={orgSchema}
          defaults={orgDefaults()}
          fields={orgFields()}
          submitLabel="Create organisation"
          success="Organisation created"
          onSubmit={async (values) => {
            const org = await api<Organization>('/organizations', {
              method: 'POST',
              body: blanksToNull(values),
            });
            await reload(org.id);
          }}
        />
      </div>
    </main>
  );
}
