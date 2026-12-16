import type { UseQueryResult } from '@tanstack/react-query';
import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react';
import type { ReactNode } from 'react';
import type { Paged } from '../lib/types';
import { useUrlState } from '../lib/url';
import { EmptyState, Loaded } from './states';
import { Button } from './ui';

export interface Column<T> {
  header: string;
  render: (row: T) => ReactNode;
  /** Right-aligned tabular figures. */
  numeric?: boolean;
  sortKey?: string;
}

export function Table<T>({
  caption,
  columns,
  rows,
  rowKey,
  sort,
  onSort,
  footer,
}: {
  caption: string;
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string;
  sort?: string;
  onSort?: (sort: string) => void;
  footer?: ReactNode;
}) {
  return (
    // Focusable so that keyboard users can scroll a wide table.
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
    <div className="overflow-x-auto" role="region" aria-label={caption} tabIndex={0}>
      <table className="w-full border-collapse text-left">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-border bg-page text-xs text-muted">
            {columns.map((column) => {
              const key = column.sortKey;
              const active = Boolean(key) && sort?.replace('-', '') === key;
              const descending = active && sort?.startsWith('-');
              const Icon = active ? (descending ? ArrowDown : ArrowUp) : ArrowUpDown;
              return (
                <th
                  key={column.header}
                  scope="col"
                  aria-sort={active ? (descending ? 'descending' : 'ascending') : undefined}
                  className={`px-3 py-2 font-medium whitespace-nowrap ${column.numeric ? 'text-right' : ''}`}
                >
                  {key && onSort ? (
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 font-medium"
                      onClick={() => onSort(active && !descending ? `-${key}` : key)}
                    >
                      {column.header}
                      <Icon className="size-3" aria-hidden />
                    </button>
                  ) : (
                    column.header
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={rowKey(row, index)} className="border-b border-border last:border-0 hover:bg-navy-50/50">
              {columns.map((column) => (
                <td
                  key={column.header}
                  className={`px-3 py-1.5 align-top ${column.numeric ? 'text-right whitespace-nowrap tabular-nums' : ''}`}
                >
                  {column.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
        {footer}
      </table>
    </div>
  );
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
}) {
  if (total <= pageSize && page === 1) return null;
  const last = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav aria-label="Pagination" className="flex items-center justify-between border-t border-border px-3 py-2">
      <span className="text-muted">
        {total === 0 ? 0 : Math.min((page - 1) * pageSize + 1, total)}–{Math.min(page * pageSize, total)} of{' '}
        {total}
      </span>
      <span className="flex items-center gap-2">
        <Button small disabled={page <= 1} onClick={() => onPage(Math.min(page - 1, last))}>
          Previous
        </Button>
        <span>
          Page {page} of {last}
        </span>
        <Button small disabled={page >= last} onClick={() => onPage(page + 1)}>
          Next
        </Button>
      </span>
    </nav>
  );
}

/** A server-paged table with loading, empty and error states, driven by the URL. */
export function ListTable<T>({
  caption,
  query,
  columns,
  rowKey,
  empty,
  defaultSort,
}: {
  caption: string;
  query: UseQueryResult<Paged<T>>;
  columns: Column<T>[];
  rowKey: (row: T) => string;
  empty: ReactNode;
  defaultSort?: string;
}) {
  const url = useUrlState();
  return (
    <div className="rounded border border-border bg-surface">
      <Loaded query={query}>
        {({ data, meta }) => (
          <>
            {data.length === 0 ? (
              <EmptyState title={meta.total ? 'This page is empty' : 'Nothing to show'}>
                {meta.total ? <Button onClick={() => url.set({ page: null })}>Go to page 1</Button> : empty}
              </EmptyState>
            ) : (
              <Table
                caption={caption}
                columns={columns}
                rows={data}
                rowKey={rowKey}
                sort={url.get('sort') || defaultSort}
                onSort={(sort) => url.set({ sort })}
              />
            )}
            <Pagination
              page={meta.page}
              pageSize={meta.page_size}
              total={meta.total}
              onPage={(page) => url.set({ page: String(page) })}
            />
          </>
        )}
      </Loaded>
    </div>
  );
}
