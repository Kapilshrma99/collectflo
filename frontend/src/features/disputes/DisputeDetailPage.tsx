import { Download } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { z } from 'zod';
import { useAuth } from '../../app/authContext';
import { ActivityList } from '../../components/ActivityList';
import { StatusBadge } from '../../components/Badge';
import { Field } from '../../components/Field';
import { FormModal, SchemaForm } from '../../components/SchemaForm';
import { Loaded } from '../../components/states';
import { useToast } from '../../components/toastContext';
import { Button, Details, PageHeader, Panel, Stat, StatStrip } from '../../components/ui';
import { api } from '../../lib/api';
import { download } from '../../lib/download';
import { formatBytes, formatDate, formatDateTime } from '../../lib/format';
import { ACTIVE_DISPUTE_STATUSES, DISPUTE_CATEGORIES, DISPUTE_STATUSES, label, options } from '../../lib/labels';
import { formatMoney, toPaise } from '../../lib/money';
import { useMemberOptions } from '../../lib/org';
import { useAction, useItem } from '../../lib/query';
import type { Attachment, DisputeDetail } from '../../lib/types';
import { money, optional, optionalMoney, required, wireMoney } from '../../lib/validation';

const isClosed = (status: string) => status === 'resolved' || status === 'rejected';

function statusSchema(disputedAmount: string) {
  return z
    .object({
      status: z.string(),
      resolution_notes: optional(4000),
      credit_note_amount: optionalMoney,
      credit_note_reference: optional(64),
    })
    .superRefine((v, ctx) => {
      const issue = (path: string, message: string) => ctx.addIssue({ code: 'custom', path: [path], message });
      if (isClosed(v.status) && !v.resolution_notes.trim())
        issue('resolution_notes', 'Required to close a dispute');
      if (v.status !== 'resolved' || !v.credit_note_amount) return;
      if (!money.safeParse(v.credit_note_amount).success) issue('credit_note_amount', 'Enter an amount above zero');
      else if ((toPaise(v.credit_note_amount) ?? 0) > (toPaise(disputedAmount) ?? 0))
        issue('credit_note_amount', 'Cannot be more than the disputed amount');
    });
}

function StatusModal({ dispute, onClose }: { dispute: DisputeDetail; onClose: () => void }) {
  const { can } = useAuth();
  // A closed dispute can only be reopened: the server refuses to close it twice.
  const next = (isClosed(dispute.status) ? ACTIVE_DISPUTE_STATUSES : DISPUTE_STATUSES).filter(
    (s) => s !== dispute.status,
  );
  const mayCredit = can('adjustments:write');
  return (
    <FormModal
      title={isClosed(dispute.status) ? 'Reopen dispute' : 'Change dispute status'}
      intro={`Currently ${label(dispute.status).toLowerCase()}. Invoice balance ${formatMoney(dispute.invoice_balance)}.`}
      onClose={onClose}
      schema={statusSchema(dispute.disputed_amount)}
      columns={1}
      defaults={{
        status: next[0] ?? 'open',
        resolution_notes: '',
        credit_note_amount: '',
        credit_note_reference: '',
      }}
      fields={[
        { name: 'status', label: 'New status', type: 'select', options: options(next) },
        {
          name: 'resolution_notes',
          label: 'Resolution notes',
          type: 'textarea',
          required: true,
          show: (v) => isClosed(String(v.status)),
        },
        {
          name: 'credit_note_amount',
          label: 'Issue a credit note (₹, optional)',
          type: 'money',
          hint: `Reduces the invoice balance. At most ${formatMoney(dispute.disputed_amount)}; one per dispute.`,
          show: (v) => v.status === 'resolved' && mayCredit,
        },
        {
          name: 'credit_note_reference',
          label: 'Credit note number',
          show: (v) => v.status === 'resolved' && mayCredit,
        },
      ]}
      submitLabel="Update status"
      success="Status updated"
      onSubmit={(v) => {
        const credit = v.status === 'resolved' && mayCredit ? wireMoney(v.credit_note_amount) : '';
        return api(`/disputes/${dispute.id}/status`, {
          method: 'POST',
          body: {
            status: v.status,
            resolution_notes: isClosed(v.status) ? v.resolution_notes : null,
            credit_note_amount: credit || null,
            credit_note_reference: credit ? v.credit_note_reference || null : null,
          },
        });
      }}
    />
  );
}

const editSchema = z.object({
  category: z.string(),
  disputed_amount: money,
  assigned_to: z.string(),
  explanation: required(4000),
});

function EditModal({ dispute, onClose }: { dispute: DisputeDetail; onClose: () => void }) {
  const members = useMemberOptions();
  const known = members.some((m) => m.value === dispute.assigned_to);
  return (
    <FormModal
      title="Edit dispute"
      onClose={onClose}
      schema={editSchema}
      defaults={{
        category: dispute.category,
        disputed_amount: dispute.disputed_amount,
        assigned_to: dispute.assigned_to ?? '',
        explanation: dispute.explanation,
      }}
      fields={[
        { name: 'category', label: 'Category', type: 'select', options: options(DISPUTE_CATEGORIES) },
        { name: 'disputed_amount', label: 'Disputed amount (₹)', type: 'money' },
        {
          name: 'assigned_to',
          label: 'Assigned to',
          type: 'select',
          wide: true,
          options: [
            { value: '', label: 'Nobody' },
            ...(dispute.assigned_to && !known
              ? [{ value: dispute.assigned_to, label: dispute.assigned_name ?? 'Former member' }]
              : []),
            ...members,
          ],
        },
        { name: 'explanation', label: 'Explanation', type: 'textarea' },
      ]}
      submitLabel="Save changes"
      success="Dispute saved"
      onSubmit={(v) =>
        api(`/disputes/${dispute.id}`, {
          method: 'PATCH',
          body: { ...v, disputed_amount: wireMoney(v.disputed_amount), assigned_to: v.assigned_to || null },
        })
      }
    />
  );
}

function Comments({ dispute }: { dispute: DisputeDetail }) {
  const { can } = useAuth();
  const [count, setCount] = useState(0);
  return (
    <Panel title="Comments">
      {dispute.comments.length === 0 && <p className="text-muted">No comments yet.</p>}
      <ul className="space-y-2">
        {dispute.comments.map((c) => (
          <li key={c.id} className="border-b border-border pb-2">
            <p className="whitespace-pre-line">{c.body}</p>
            <p className="text-xs text-muted">
              {c.author_name} · {formatDateTime(c.created_at)}
            </p>
          </li>
        ))}
      </ul>
      {can('disputes:write') && (
        <div className="mt-3">
          <SchemaForm
            key={count}
            schema={z.object({ body: required(4000) })}
            columns={1}
            defaults={{ body: '' }}
            fields={[{ name: 'body', label: 'Add a comment', type: 'textarea' }]}
            submitLabel="Add comment"
            onSubmit={async (body) => {
              await api(`/disputes/${dispute.id}/comments`, { method: 'POST', body });
              setCount((n) => n + 1);
            }}
          />
        </div>
      )}
    </Panel>
  );
}

function Evidence({ dispute }: { dispute: DisputeDetail }) {
  const { can } = useAuth();
  const toast = useToast();
  const [picked, setPicked] = useState(0);
  const upload = useAction(
    (file: File) => {
      const body = new FormData();
      body.append('file', file);
      return api(`/disputes/${dispute.id}/attachments`, { method: 'POST', body });
    },
    { success: 'Evidence uploaded' },
  );
  const fetchFile = (a: Attachment) =>
    void download(`/disputes/${dispute.id}/attachments/${a.id}`, a.filename).catch((e: Error) =>
      toast.error(e.message),
    );
  return (
    <Panel title="Evidence">
      {dispute.attachments.length === 0 && <p className="text-muted">No files attached.</p>}
      <ul className="space-y-1">
        {dispute.attachments.map((a) => (
          <li key={a.id} className="flex items-center justify-between gap-2 border-b border-border py-1">
            <span className="min-w-0 break-all">
              {a.filename}
              <span className="ml-2 text-xs text-muted">
                {formatBytes(a.size)} · {formatDate(a.created_at)}
              </span>
            </span>
            <Button small onClick={() => fetchFile(a)} aria-label={`Download ${a.filename}`}>
              <Download className="size-3" aria-hidden /> Download
            </Button>
          </li>
        ))}
      </ul>
      {can('disputes:write') && (
        <div className="mt-3">
          <Field label="Attach a file" hint="PDF, PNG, JPEG or WEBP, up to 10 MB">
            {(control) => (
              <input
                {...control}
                key={picked}
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.webp"
                disabled={upload.isPending}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) upload.mutate(file, { onSettled: () => setPicked((n) => n + 1) });
                }}
              />
            )}
          </Field>
          {upload.isPending && <p role="status">Uploading…</p>}
        </div>
      )}
    </Panel>
  );
}

function DisputeView({ dispute }: { dispute: DisputeDetail }) {
  const { can } = useAuth();
  const [dialog, setDialog] = useState<'status' | 'edit' | null>(null);
  const closed = isClosed(dispute.status);
  return (
    <>
      <PageHeader
        title={`${label(dispute.category)} dispute`}
        meta={
          <>
            <StatusBadge status={dispute.status} />
            <Link className="link" to={`/customers/${dispute.customer_id}`}>
              {dispute.customer_name}
            </Link>
            <Link className="link" to={`/invoices/${dispute.invoice_id}`}>
              Invoice {dispute.invoice_number}
            </Link>
          </>
        }
        actions={
          can('disputes:write') && (
            <>
              {!closed && <Button onClick={() => setDialog('edit')}>Edit or assign</Button>}
              <Button variant="primary" onClick={() => setDialog('status')}>
                {closed ? 'Reopen' : 'Change status'}
              </Button>
            </>
          )
        }
      />
      <div className="space-y-4">
        <StatStrip>
          <Stat label="Disputed amount" value={formatMoney(dispute.disputed_amount)} tone="warning" />
          <Stat label="Invoice balance" value={formatMoney(dispute.invoice_balance)} />
          <Stat label="Owner" value={dispute.assigned_name ?? 'Unassigned'} />
          <Stat label="Raised" value={formatDate(dispute.created_at)} />
        </StatStrip>
        <Panel>
          <Details
            items={[
              ['Explanation', dispute.explanation],
              ['Resolution notes', dispute.resolution_notes],
              ['Closed', dispute.resolved_at ? formatDateTime(dispute.resolved_at) : null],
            ]}
          />
        </Panel>
        <div className="grid gap-4 lg:grid-cols-2">
          <Comments dispute={dispute} />
          <Evidence dispute={dispute} />
        </div>
        <ActivityList entityType="dispute" entityId={dispute.id} />
      </div>
      {dialog === 'status' && <StatusModal dispute={dispute} onClose={() => setDialog(null)} />}
      {dialog === 'edit' && <EditModal dispute={dispute} onClose={() => setDialog(null)} />}
    </>
  );
}

export default function DisputeDetailPage() {
  const { id = '' } = useParams();
  const query = useItem<DisputeDetail>(`/disputes/${id}`);
  return (
    <Loaded query={query} rows={8}>
      {(dispute) => <DisputeView key={dispute.id} dispute={dispute} />}
    </Loaded>
  );
}
