import type { ReactNode } from 'react';

export function AuthShell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="mx-auto max-w-sm px-4 py-12">
      <p className="mb-1 text-sm font-semibold text-navy-700">CollectFlow</p>
      <h1 className="mb-4 text-xl font-semibold">{title}</h1>
      <div className="rounded border border-border bg-surface p-4">{children}</div>
    </main>
  );
}
