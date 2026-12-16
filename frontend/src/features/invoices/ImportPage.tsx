import { Download } from 'lucide-react';
import { useState } from 'react';
import { useAuth } from '../../app/authContext';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Table } from '../../components/DataTable';
import { Field } from '../../components/Field';
import { useToast } from '../../components/toastContext';
import { Button, ButtonLink, PageHeader, Panel, Stat, StatStrip } from '../../components/ui';
import { api } from '../../lib/api';
import { download } from '../../lib/download';
import { formatDate } from '../../lib/format';
import { formatMoney } from '../../lib/money';
import { useAction } from '../../lib/query';
import type { ImportPreview, ImportResult } from '../../lib/types';

export default function ImportPage() {
  const { can } = useAuth();
  const toast = useToast();
  const [file, setFile] = useState<File | null>(null);
  const [createCustomers, setCreateCustomers] = useState(can('customers:write'));
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [confirming, setConfirming] = useState(false);

  const upload = useAction<void, ImportPreview>(
    () => {
      const body = new FormData();
      body.append('file', file as File);
      body.append('create_customers', String(createCustomers));
      return api<ImportPreview>('/invoices/import/preview', { method: 'POST', body });
    },
    { onDone: setPreview },
  );
  const commit = useAction<string, ImportResult>(
    (jobId) => api<ImportResult>(`/invoices/import/${jobId}/commit`, { method: 'POST' }),
    {
      success: 'Invoices imported',
      onDone: (data) => {
        setResult(data);
        setPreview(null);
        setConfirming(false);
      },
    },
  );
  const reset = () => {
    setPreview(null);
    setResult(null);
  };

  return (
    <>
      <PageHeader
        title="Import invoices"
        meta="Nothing is saved until you confirm the preview."
        actions={<ButtonLink to="/invoices">Back to invoices</ButtonLink>}
      />
      <div className="space-y-4">
        <Panel title="1. Choose a CSV file">
          <p className="mb-3 text-muted">
            Use the template columns. Dates may be 31-03-2026 or 2026-03-31. An outstanding amount lower than
            the total records the difference as received before import.
          </p>
          <div className="flex flex-wrap items-end gap-3">
            <Button
              onClick={() =>
                void download('/invoices/import/template', 'collectflow-invoices.csv').catch((e: Error) =>
                  toast.error(e.message),
                )
              }
            >
              <Download className="size-4" aria-hidden /> Download template
            </Button>
            <Field label="CSV file">
              {(control) => (
                <input
                  {...control}
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(e) => {
                    setFile(e.target.files?.[0] ?? null);
                    reset();
                  }}
                />
              )}
            </Field>
            {can('customers:write') && (
              <label className="flex h-8 items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={createCustomers}
                  onChange={(e) => {
                    setCreateCustomers(e.target.checked);
                    reset();
                  }}
                />
                Create missing customers
              </label>
            )}
            <Button variant="primary" disabled={!file} busy={upload.isPending} onClick={() => upload.mutate()}>
              Preview
            </Button>
          </div>
        </Panel>

        {result && (
          <Panel title="Import complete">
            <p role="status">
              Created {result.created_invoices} invoices and {result.created_customers} customers;{' '}
              {result.opening_balances} opening balances recorded.
            </p>
            <p className="mt-2">
              <ButtonLink to="/invoices">View invoices</ButtonLink>
            </p>
          </Panel>
        )}

        {preview && (
          <>
            <StatStrip>
              <Stat label="Rows in file" value={preview.total_rows} />
              <Stat label="Ready to import" value={preview.valid_rows} tone="success" />
              <Stat label="Rows with errors" value={preview.total_rows - preview.valid_rows} tone="danger" />
              <Stat label="New customers" value={preview.new_customers.length} />
            </StatStrip>
            {preview.errors.length > 0 && (
              <Panel title="Row errors (these rows are skipped)" flush>
                <Table
                  caption="Row errors"
                  rows={preview.errors}
                  rowKey={(_, i) => String(i)}
                  columns={[
                    { header: 'Row', numeric: true, render: (e) => e.row },
                    { header: 'Column', render: (e) => e.field },
                    { header: 'Problem', render: (e) => e.message },
                  ]}
                />
              </Panel>
            )}
            {preview.new_customers.length > 0 && (
              <Panel title="Customers that will be created">
                <p>{preview.new_customers.join(', ')}</p>
              </Panel>
            )}
            {preview.preview.length > 0 && (
              <Panel
                title={`2. Check the rows (showing ${preview.preview.length} of ${preview.valid_rows})`}
                flush
              >
                <Table
                  caption="Rows to import"
                  rows={preview.preview}
                  rowKey={(r) => String(r.row)}
                  columns={[
                    { header: 'Row', numeric: true, render: (r) => r.row },
                    { header: 'Customer', render: (r) => r.customer_name },
                    { header: 'Invoice', render: (r) => r.invoice_number },
                    { header: 'Invoice date', render: (r) => formatDate(r.invoice_date) },
                    { header: 'Due date', render: (r) => formatDate(r.due_date) },
                    { header: 'Total', numeric: true, render: (r) => formatMoney(r.total_amount) },
                    { header: 'Outstanding', numeric: true, render: (r) => formatMoney(r.outstanding_amount) },
                  ]}
                />
              </Panel>
            )}
            <div className="flex justify-end">
              <Button variant="primary" disabled={preview.valid_rows === 0} onClick={() => setConfirming(true)}>
                Import {preview.valid_rows} invoices
              </Button>
            </div>
          </>
        )}
      </div>
      {confirming && preview && (
        <ConfirmDialog
          title={`Import ${preview.valid_rows} invoices?`}
          confirmLabel="Import"
          busy={commit.isPending}
          onClose={() => setConfirming(false)}
          onConfirm={() => commit.mutate(preview.job_id)}
        >
          <p>Rows with errors are left out. {preview.new_customers.length} new customers will be created.</p>
        </ConfirmDialog>
      )}
    </>
  );
}
