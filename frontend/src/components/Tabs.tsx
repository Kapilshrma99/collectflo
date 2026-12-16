import type { ReactNode } from 'react';
import { useUrlState } from '../lib/url';

export interface Tab {
  id: string;
  label: string;
  render: () => ReactNode;
}

/** Tab choice lives in ?tab=. Switching tabs drops the previous tab's paging and sorting. */
export function Tabs({ tabs, label }: { tabs: Tab[]; label: string }) {
  const url = useUrlState();
  const active = tabs.find((t) => t.id === url.get('tab')) ?? tabs[0];
  if (!active) return null;
  const select = (id: string) => url.set({ tab: id, sort: null, search: null });
  return (
    <div>
      <div role="tablist" aria-label={label} className="mb-3 flex overflow-x-auto border-b border-border">
        {tabs.map((tab, index) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            id={`tab-${tab.id}`}
            aria-selected={tab.id === active.id}
            aria-controls="tabpanel"
            tabIndex={tab.id === active.id ? 0 : -1}
            onClick={() => select(tab.id)}
            onKeyDown={(event) => {
              const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
              if (!step) return;
              const next = tabs[(index + step + tabs.length) % tabs.length];
              if (next) {
                select(next.id);
                document.getElementById(`tab-${next.id}`)?.focus();
              }
            }}
            className={`-mb-px border-b-2 px-3 py-2 whitespace-nowrap ${
              tab.id === active.id ? 'border-navy-900 font-semibold' : 'border-transparent text-muted'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="tabpanel" aria-labelledby={`tab-${active.id}`}>
        {active.render()}
      </div>
    </div>
  );
}
