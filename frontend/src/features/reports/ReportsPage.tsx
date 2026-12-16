import { Download } from 'lucide-react';
import { useState } from 'react';
import { useAuth } from '../../app/authContext';
import { CustomerPicker } from '../../components/CustomerPicker';
import { Pagination, Table, type Column } from '../../components/DataTable';
import { DateFilter, FilterBar, SelectFilter } from '../../components/filters';
import { EmptyState, Loaded } from '../../components/states';
import { useToast } from '../../components/toastContext';
import { Button, PageHeader } from '../../components/ui';
import { download } from '../../lib/download';
import { formatDate } from '../../lib/format';
import { label } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useItem } from '../../lib/query';
import type { Report } from '../../lib/types';
import { useUrlState } from '../../lib/url';

const REPORTS = [
  { value: 'outstanding', label: 'Outstanding invoices', dated: false, byCustomer: true },
  { value: 'ageing', label: 'Ageing by customer', dated: false, byCustomer: true },
  { value: 'overdue', label: 'Overdue invoices', dated: false, byCustomer: true },
  { value: 'disputed', label: 'Disputed invoices', dated: false, byCustomer: true },
  { value: 'missed-promises', label: 'Missed promises', dated: true, byCustomer: true },
  { value: 'performance', label: 'Team performance', dated: true, byCustomer: false },
  { value: 'collections', label: 'Collections', dated: true, byCustomer: true },
] as const;
const PAGE_SIZE = 100;

type Row = Report['rows'][number];

function cell(
  type: Report['columns'][number]['type'],
  key: string,
  value: string | number | null | undefined,
) {
  if (value === null || value === undefined || value === '') return '—';
  if (type === 'money') return formatMoney(String(value));
  if (type === 'date') return formatDate(String(value));
  if (key === 'status' || key === 'method') return label(String(value));
  return value;
}

export default function ReportsPage() {
  const { can } = useAuth();
  const toast = useToast();
  const url = useUrlState();
  const [exporting, setExporting] = useState(false);
  const report = REPORTS.find((r) => r.value === url.get('report')) ?? REPORTS[0];
  const customerId = report.byCustomer ? url.get('customer_id') : '';
  const filters = {
    customer_id: customerId,
    from: report.dated ? url.get('from') : '',
    to: report.dated ? url.get('to') : '',
  };
  const query = useItem<Report>(`/reports/${report.value}`, filters);

  const exportCsv = async () => {
    setExporting(true);
    try {
      await download(`/reports/${report.value}.csv`, `collectflow-${report.value}.csv`, filters);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Export failed.');
    } finally {
      setExporting(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Reports"
        meta={report.dated ? 'Without dates, covers the financial year to date.' : 'As of today.'}
        actions={
          can('reports:export') && (
            <Button busy={exporting} onClick={() => void exportCsv()}>
              <Download className="size-4" aria-hidden /> Export CSV
            </Button>
          )
        }
      />
      <FilterBar>
        <SelectFilter name="report" label="Report" all={null} fallback="outstanding" options={[...REPORTS]} />
        {report.dated && (
          <>
            <DateFilter name="from" label="From" />
            <DateFilter name="to" label="To" />
          </>
        )}
        {report.byCustomer && (
          <div className="w-72">
            <CustomerPicker
              value={customerId}
              label="Customer (all if blank)"
              onChange={(id) => url.set({ customer_id: id })}
            />
          </div>
        )}
      </FilterBar>
      <div className="rounded border border-border bg-surface">
        <Loaded query={query}>
          {({ columns, rows, totals, truncated }) => {
            if (rows.length === 0) return <EmptyState title="No rows for these filters" />;
            const page = Math.min(url.page, Math.ceil(rows.length / PAGE_SIZE));
            const tableColumns: Column<Row>[] = columns.map((c) => ({
              header: c.label,
              numeric: c.type === 'money' || c.type === 'number',
              render: (row) => cell(c.type, c.key, row[c.key]),
            }));
            return (
              <>
                {truncated && (
                  <p role="note" className="border-b border-border bg-amber-50 px-3 py-2 text-warning">
                    Only the first {rows.length} rows are listed here. The totals cover every row, and the CSV
                    export includes all rows.
                  </p>
                )}
                <Table
                  caption={report.label}
                  columns={tableColumns}
                  rows={rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)}
                  rowKey={(_, i) => String(i)}
                  footer={
                    Object.keys(totals).length > 0 && (
                      <tfoot>
                        <tr className="border-t-2 border-border bg-page font-semibold">
                          {columns.map((c, i) => (
                            <td
                              key={c.key}
                              className={`px-3 py-2 ${c.type === 'text' || c.type === 'date' ? '' : 'text-right whitespace-nowrap tabular-nums'}`}
                            >
                              {c.key in totals ? cell(c.type, c.key, totals[c.key]) : i === 0 ? 'Total' : ''}
                            </td>
                          ))}
                        </tr>
                      </tfoot>
                    )
                  }
                />
                <Pagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  total={rows.length}
                  onPage={(next) => url.set({ page: String(next) })}
                />
              </>
            );
          }}
        </Loaded>
      </div>
    </>
  );
}
