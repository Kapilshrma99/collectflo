import { useEffect, useState } from 'react';
import { useItem, useList } from '../lib/query';
import type { Customer } from '../lib/types';
import { Field } from './Field';
import { inputClass } from './styles';
import { Button } from './ui';

/** Search-as-you-type, so organisations with thousands of customers stay usable. */
export function CustomerPicker({
  value,
  onChange,
  error,
  label = 'Customer',
}: {
  value: string;
  onChange: (id: string) => void;
  error?: string;
  label?: string;
}) {
  const [text, setText] = useState('');
  const [search, setSearch] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => setSearch(text.trim()), 250);
    return () => clearTimeout(timer);
  }, [text]);
  const selected = useItem<Customer>(`/customers/${value}`, undefined, Boolean(value));
  const matches = useList<Customer>('/customers', { search, page_size: 8, sort: 'name' }, !value);

  if (value) {
    return (
      <Field label={label} error={error}>
        {(control) => (
          <div className="flex gap-2">
            <input
              {...control}
              readOnly
              className={inputClass}
              value={selected.data?.name ?? (selected.isError ? 'Could not load customer' : 'Loading…')}
            />
            <Button
              onClick={() => {
                setText('');
                onChange('');
              }}
            >
              Change
            </Button>
          </div>
        )}
      </Field>
    );
  }
  return (
    <div>
      <Field label={label} error={error} required>
        {(control) => (
          <input
            {...control}
            type="search"
            autoComplete="off"
            placeholder="Type a customer name"
            className={inputClass}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        )}
      </Field>
      <ul className="mt-1 max-h-48 overflow-y-auto rounded border border-border" aria-label="Matching customers">
        {matches.data?.data.map((customer) => (
          <li key={customer.id}>
            <button
              type="button"
              className="block w-full px-2 py-1 text-left hover:bg-navy-50"
              onClick={() => onChange(customer.id)}
            >
              {customer.name}
            </button>
          </li>
        ))}
        {matches.data?.data.length === 0 && <li className="px-2 py-1 text-muted">No matching customers.</li>}
        {matches.isError && <li className="px-2 py-1 text-danger">{matches.error.message}</li>}
        {matches.isPending && <li className="px-2 py-1 text-muted">Searching…</li>}
      </ul>
    </div>
  );
}
