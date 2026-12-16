import { useAuth } from '../../app/authContext';
import { SchemaForm } from '../../components/SchemaForm';
import { Loaded } from '../../components/states';
import { PageHeader, Panel } from '../../components/ui';
import { api } from '../../lib/api';
import { useOrganization } from '../../lib/org';
import { blanksToNull } from '../../lib/validation';
import { orgDefaults, orgFields, orgSchema } from './orgForm';

export default function SettingsPage() {
  const { can, reload } = useAuth();
  const query = useOrganization();
  const editable = can('org:write');
  return (
    <>
      <PageHeader title="Organisation settings" />
      <div className="max-w-2xl">
        <Panel>
          <Loaded query={query}>
            {(org) => (
              <>
                {!editable && <p className="mb-3 text-muted">Only an owner or admin can change these details.</p>}
                <SchemaForm
                  key={org.id}
                  schema={orgSchema}
                  readOnly={!editable}
                  defaults={orgDefaults(org)}
                  fields={orgFields(org.timezone)}
                  submitLabel="Save changes"
                  success="Settings saved"
                  onSubmit={async (values) => {
                    await api('/organizations/current', { method: 'PATCH', body: blanksToNull(values) });
                    await reload();
                  }}
                />
              </>
            )}
          </Loaded>
        </Panel>
      </div>
    </>
  );
}
