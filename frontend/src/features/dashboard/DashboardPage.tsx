import { Link } from 'react-router-dom';
import { useAuth } from '../../app/authContext';
import { Table } from '../../components/DataTable';
import { DateFilter, FilterBar } from '../../components/filters';
import { EmptyState, Loaded } from '../../components/states';
import { PageHeader, Panel, Stat, StatStrip } from '../../components/ui';
import { formatDate, formatMonth } from '../../lib/format';
import { label } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useItem, useList } from '../../lib/query';
import type {
  AgeingBucket,
  CategoryTotal,
  DashboardSummary,
  MonthTotal,
  PaymentPromise,
  Performance,
} from '../../lib/types';
import { useUrlState } from '../../lib/url';
import { MoneyBars } from './Charts';

function Attention({ summary }: { summary: DashboardSummary }) {
  const review = useList<PaymentPromise>('/promises', { needs_review: true, page_size: 5 });
  const links = [
    {
      to: '/promises?status=missed',
      count: summary.customers_with_missed_promises,
      text: summary.customers_with_missed_promises === 1 ? 'customer with missed promises' : 'customers with missed promises',
    },
    {
      to: '/followups?scope=all&overdue=true',
      count: summary.overdue_followups,
      text: summary.overdue_followups === 1 ? 'overdue follow-up' : 'overdue follow-ups',
    },
    { to: '/invoices?overdue=true', count: summary.overdue_invoices, text: summary.overdue_invoices === 1 ? 'overdue invoice' : 'overdue invoices' },
  ];
  return (
    <Panel title="Needs attention" flush>
      <ul>
        {links.map((item) => (
          <li key={item.to} className="border-b border-border px-4 py-2">
            <Link className="link" to={item.to}>
              <strong>{item.count}</strong> {item.text}
            </Link>
          </li>
        ))}
      </ul>
      <Loaded query={review} rows={2}>
        {({ data, meta }) =>
          meta.total === 0 ? (
            <p className="px-4 py-2 text-muted">No promises are waiting for review.</p>
          ) : (
            <div className="px-4 py-2">
              <Link className="link font-medium" to="/promises?needs_review=true">
                {meta.total === 1
                  ? '1 promise has received money and needs a decision'
                  : `${meta.total} promises have received money and need a decision`}
              </Link>
              <ul className="mt-1">
                {data.map((p) => (
                  <li key={p.id}>
                    <Link className="link" to={`/invoices/${p.invoice_id}`}>
                      {p.invoice_number}
                    </Link>{' '}
                    {p.customer_name}: {formatMoney(p.received_since_promise)} of {formatMoney(p.amount)}
                  </li>
                ))}
              </ul>
            </div>
          )
        }
      </Loaded>
    </Panel>
  );
}

export default function DashboardPage() {
  const { can } = useAuth();
  const url = useUrlState();
  const period = { from: url.get('from'), to: url.get('to') };
  const summary = useItem<DashboardSummary>('/dashboard/summary', period);
  const ageing = useItem<AgeingBucket[]>('/dashboard/ageing');
  const collections = useItem<MonthTotal[]>('/dashboard/collections', { months: 6 });
  const disputes = useItem<CategoryTotal[]>('/dashboard/disputes');
  const performance = useItem<Performance[]>('/dashboard/performance', period);

  return (
    <>
      <PageHeader title="Dashboard" />
      <FilterBar>
        <DateFilter name="from" label="Collected from" />
        <DateFilter name="to" label="Collected to" />
      </FilterBar>
      <div className="space-y-4">
        <Loaded query={summary} rows={3}>
          {(s) => (
            <>
              <StatStrip>
                <Stat label="Outstanding" value={formatMoney(s.outstanding)} />
                <Stat label="Overdue" value={formatMoney(s.overdue)} tone="danger" />
                <Stat label="Disputed" value={formatMoney(s.disputed)} tone="warning" />
                <Stat label="Promised (pending)" value={formatMoney(s.promised)} />
                <Stat
                  label="Collected"
                  value={formatMoney(s.collected)}
                  hint={`${formatDate(s.period_from)} to ${formatDate(s.period_to)}`}
                  tone="success"
                />
              </StatStrip>
              {can('followups:read') && <Attention summary={s} />}
            </>
          )}
        </Loaded>
        <div className="grid gap-4 xl:grid-cols-2">
          <Panel title="Ageing of outstanding">
            <Loaded query={ageing}>
              {(rows) => (
                <MoneyBars
                  title="Outstanding amount by days overdue"
                  data={rows.map((r) => ({ name: label(r.bucket), amount: r.amount }))}
                />
              )}
            </Loaded>
          </Panel>
          <Panel title="Collections, last 6 months">
            <Loaded query={collections}>
              {(rows) => (
                <MoneyBars
                  title="Amount collected per month"
                  data={rows.map((r) => ({ name: formatMonth(r.month), amount: r.amount }))}
                />
              )}
            </Loaded>
          </Panel>
        </div>
        <Panel title="Open disputes by category" flush>
          <Loaded query={disputes}>
            {(rows) =>
              rows.length === 0 ? (
                <EmptyState title="No open disputes" />
              ) : (
                <Table
                  caption="Open disputes by category"
                  rows={rows}
                  rowKey={(r) => r.category}
                  columns={[
                    {
                      header: 'Category',
                      render: (r) => (
                        <Link className="link" to={`/disputes?active=true&category=${r.category}`}>
                          {label(r.category)}
                        </Link>
                      ),
                    },
                    { header: 'Disputes', numeric: true, render: (r) => r.count },
                    { header: 'Amount', numeric: true, render: (r) => formatMoney(r.amount) },
                  ]}
                />
              )
            }
          </Loaded>
        </Panel>
        <Panel title="Team performance" flush>
          <Loaded query={performance}>
            {(rows) => (
              <Table
                caption="Team performance"
                rows={rows}
                rowKey={(r) => r.user_id}
                columns={[
                  { header: 'Team member', render: (r) => r.name },
                  { header: 'Recovered on promises', numeric: true, render: (r) => formatMoney(r.recovered) },
                  { header: 'Promises', numeric: true, render: (r) => r.promises_made },
                  { header: 'Kept', numeric: true, render: (r) => r.promises_kept },
                  { header: 'Missed', numeric: true, render: (r) => r.promises_missed },
                  { header: 'Follow-ups done', numeric: true, render: (r) => r.followups_done },
                  { header: 'Follow-ups open', numeric: true, render: (r) => r.followups_open },
                  { header: 'Open disputes', numeric: true, render: (r) => r.open_disputes },
                ]}
              />
            )}
          </Loaded>
        </Panel>
      </div>
    </>
  );
}
