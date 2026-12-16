import { Plus } from 'lucide-react';
import { useState } from 'react';
import { z } from 'zod';
import { useAuth } from '../../app/authContext';
import { StatusBadge } from '../../components/Badge';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Table, type Column } from '../../components/DataTable';
import { Modal } from '../../components/Modal';
import { FormModal, SchemaForm } from '../../components/SchemaForm';
import { EmptyState, Loaded } from '../../components/states';
import { Button, PageHeader } from '../../components/ui';
import { api } from '../../lib/api';
import { useAction, useItem } from '../../lib/query';
import type { Invited, Member, Role } from '../../lib/types';
import { email, required } from '../../lib/validation';
import { InviteResult } from './InviteResult';

const inviteSchema = z.object({ email, full_name: required(120), role: z.string().min(1, 'Choose a role') });

function InviteModal({ roles, onClose }: { roles: Role[]; onClose: () => void }) {
  const [invited, setInvited] = useState<Invited | null>(null);
  return (
    <Modal title="Invite a team member" onClose={onClose}>
      {invited ? (
        <InviteResult invited={invited} onClose={onClose} />
      ) : (
        <SchemaForm
          schema={inviteSchema}
          columns={1}
          defaults={{ email: '', full_name: '', role: 'collection_executive' }}
          fields={[
            { name: 'full_name', label: 'Name', required: true },
            { name: 'email', label: 'Email', type: 'email', required: true },
            {
              name: 'role',
              label: 'Role',
              type: 'select',
              options: roles.map((r) => ({ value: r.code, label: r.name })),
            },
          ]}
          submitLabel="Send invitation"
          onCancel={onClose}
          onSubmit={async (body) => {
            setInvited(await api<Invited>('/users/invitations', { method: 'POST', body }));
          }}
        />
      )}
    </Modal>
  );
}

type Dialog =
  | { type: 'invite' }
  | { type: 'role' | 'active'; member: Member }
  | { type: 'link'; invited: Invited }
  | null;

export default function TeamPage() {
  const { can, membership, me, reload } = useAuth();
  const members = useItem<Member[]>('/users');
  const roles = useItem<Role[]>('/users/roles');
  const [dialog, setDialog] = useState<Dialog>(null);
  const close = () => setDialog(null);
  const manage = can('members:write');
  const isOwner = membership?.role === 'owner';
  // Only an owner may create or change owners.
  const grantable = (roles.data ?? []).filter((r) => isOwner || r.code !== 'owner');

  const setActive = useAction(
    (member: Member) =>
      api(`/users/${member.id}`, { method: 'PATCH', body: { is_active: !member.is_active } }),
    { success: 'Member updated', onDone: close },
  );
  const resend = useAction(
    (m: Member) =>
      api<Invited>('/users/invitations', {
        method: 'POST',
        // For an unaccepted invitation the name may be masked as the email address.
        body: { email: m.email, full_name: m.full_name.slice(0, 120), role: m.role },
      }),
    { onDone: (invited) => setDialog({ type: 'link', invited }) },
  );

  const columns: Column<Member>[] = [
    {
      header: 'Name',
      render: (m) => (
        <>
          <span className="font-medium">{m.full_name}</span>
          {m.user_id === me?.id && <span className="text-muted"> (you)</span>}
          <div className="text-xs text-muted">{m.email}</div>
        </>
      ),
    },
    { header: 'Role', render: (m) => m.role_name },
    {
      header: 'Status',
      render: (m) => <StatusBadge status={!m.is_active ? 'deactivated' : m.pending ? 'invited' : 'active'} />,
    },
    {
      header: 'Actions',
      render: (m) =>
        manage && (isOwner || m.role !== 'owner') ? (
          <div className="flex flex-wrap gap-1">
            <Button small onClick={() => setDialog({ type: 'role', member: m })}>
              Change role
            </Button>
            {m.pending && m.is_active && (
              <Button
                small
                busy={resend.isPending && resend.variables?.id === m.id}
                onClick={() => resend.mutate(m)}
              >
                Invite again
              </Button>
            )}
            {/* Deactivating yourself would lock you out, so it is left to a colleague. */}
            {m.user_id !== me?.id && (
              <Button
                small
                variant={m.is_active ? 'danger' : 'secondary'}
                onClick={() => setDialog({ type: 'active', member: m })}
              >
                {m.is_active ? 'Deactivate' : 'Reactivate'}
              </Button>
            )}
          </div>
        ) : null,
    },
  ];

  return (
    <>
      <PageHeader
        title="Team"
        actions={
          manage && (
            <Button variant="primary" disabled={!roles.data} onClick={() => setDialog({ type: 'invite' })}>
              <Plus className="size-4" aria-hidden /> Invite member
            </Button>
          )
        }
      />
      <div className="rounded border border-border bg-surface">
        <Loaded query={members}>
          {(rows) =>
            rows.length === 0 ? (
              <EmptyState title="No team members" />
            ) : (
              <Table caption="Team members" columns={columns} rows={rows} rowKey={(m) => m.id} />
            )
          }
        </Loaded>
      </div>
      {dialog?.type === 'invite' && <InviteModal roles={grantable} onClose={close} />}
      {dialog?.type === 'link' && (
        <Modal title="Invitation" onClose={close}>
          <InviteResult invited={dialog.invited} onClose={close} />
        </Modal>
      )}
      {dialog?.type === 'role' && (
        <FormModal
          title={`Change role of ${dialog.member.full_name}`}
          onClose={close}
          schema={z.object({ role: z.string() })}
          columns={1}
          defaults={{ role: dialog.member.role }}
          fields={[
            {
              name: 'role',
              label: 'Role',
              type: 'select',
              options: grantable.map((r) => ({ value: r.code, label: r.name })),
            },
          ]}
          submitLabel="Change role"
          success="Role changed"
          onSubmit={async (body) => {
            await api(`/users/${dialog.member.id}`, { method: 'PATCH', body });
            if (dialog.member.user_id === me?.id) await reload();
          }}
        />
      )}
      {dialog?.type === 'active' && (
        <ConfirmDialog
          title={`${dialog.member.is_active ? 'Deactivate' : 'Reactivate'} ${dialog.member.full_name}?`}
          confirmLabel={dialog.member.is_active ? 'Deactivate' : 'Reactivate'}
          danger={dialog.member.is_active}
          busy={setActive.isPending}
          onClose={close}
          onConfirm={() => setActive.mutate(dialog.member)}
        >
          <p>
            {dialog.member.is_active
              ? 'They lose access to this organisation immediately. Their history is kept.'
              : 'They regain access with their previous role.'}
          </p>
        </ConfirmDialog>
      )}
    </>
  );
}
