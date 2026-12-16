import { CircleAlert, CircleCheck, X } from 'lucide-react';
import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { ToastContext } from './toastContext';

interface Item {
  id: number;
  kind: 'success' | 'error';
  message: string;
}

let nextId = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Item[]>([]);
  const dismiss = useCallback((id: number) => setItems((list) => list.filter((i) => i.id !== id)), []);
  const toaster = useMemo(() => {
    const push = (kind: Item['kind'], message: string) => {
      const id = nextId++;
      setItems((list) => [...list.slice(-3), { id, kind, message }]);
      setTimeout(() => dismiss(id), kind === 'error' ? 8000 : 4000);
    };
    return { success: (m: string) => push('success', m), error: (m: string) => push('error', m) };
  }, [dismiss]);

  return (
    <ToastContext.Provider value={toaster}>
      {children}
      <div aria-live="polite" className="fixed top-14 right-4 z-[60] flex w-80 max-w-[90vw] flex-col gap-2">
        {items.map((item) => (
          <div
            key={item.id}
            role={item.kind === 'error' ? 'alert' : 'status'}
            className={`flex items-start gap-2 rounded border bg-surface p-3 shadow-md ${
              item.kind === 'error' ? 'border-danger' : 'border-success'
            }`}
          >
            {item.kind === 'error' ? (
              <CircleAlert className="size-4 shrink-0 text-danger" aria-hidden />
            ) : (
              <CircleCheck className="size-4 shrink-0 text-success" aria-hidden />
            )}
            <span className="grow">
              <span className="sr-only">{item.kind === 'error' ? 'Error: ' : 'Success: '}</span>
              {item.message}
            </span>
            <button type="button" onClick={() => dismiss(item.id)} aria-label="Dismiss">
              <X className="size-4 text-muted" aria-hidden />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
