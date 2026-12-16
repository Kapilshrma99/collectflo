import { useEffect, useState, type ReactNode } from 'react';
import { useUrlState } from '../lib/url';
import { inputClass } from './styles';

export function FilterBar({ children }: { children: ReactNode }) {
  return (
    <div role="search" className="mb-3 flex flex-wrap items-end gap-2">
      {children}
    </div>
  );
}

export function SearchFilter({ placeholder }: { placeholder: string }) {
  const url = useUrlState();
  const current = url.get('search');
  const [text, setText] = useState(current);
  const [seen, setSeen] = useState(current);
  // Follow the URL when it changes underneath us (back button, a link).
  if (current !== seen) {
    setSeen(current);
    setText(current);
  }
  const { set } = url;
  useEffect(() => {
    if (text === current) return;
    const timer = setTimeout(() => set({ search: text }), 300);
    return () => clearTimeout(timer);
  }, [text, current, set]);
  return (
    <label className="w-64">
      <span className="mb-1 block text-xs text-muted">Search</span>
      <input
        type="search"
        maxLength={100}
        value={text}
        placeholder={placeholder}
        onChange={(e) => setText(e.target.value)}
        className={inputClass}
      />
    </label>
  );
}

export function SelectFilter({
  name,
  label,
  options,
  all = 'All',
  fallback = '',
}: {
  name: string;
  label: string;
  options: { value: string; label: string }[];
  all?: string | null;
  fallback?: string;
}) {
  const url = useUrlState();
  return (
    <label className="w-44">
      <span className="mb-1 block text-xs text-muted">{label}</span>
      <select
        className={inputClass}
        value={url.get(name) || fallback}
        onChange={(e) => url.set({ [name]: e.target.value })}
      >
        {all !== null && <option value="">{all}</option>}
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function DateFilter({ name, label }: { name: string; label: string }) {
  const url = useUrlState();
  return (
    <label className="w-40">
      <span className="mb-1 block text-xs text-muted">{label}</span>
      <input
        type="date"
        className={inputClass}
        value={url.get(name)}
        onChange={(e) => url.set({ [name]: e.target.value })}
      />
    </label>
  );
}

export function CheckFilter({ name, label }: { name: string; label: string }) {
  const url = useUrlState();
  return (
    <label className="flex h-8 items-center gap-1.5">
      <input
        type="checkbox"
        checked={url.get(name) === 'true'}
        onChange={(e) => url.set({ [name]: e.target.checked ? 'true' : null })}
      />
      {label}
    </label>
  );
}
