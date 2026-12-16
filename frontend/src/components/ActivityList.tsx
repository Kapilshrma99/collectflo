import { formatDateTime } from '../lib/format';
import { useItem } from '../lib/query';
import type { Activity } from '../lib/types';
import { EmptyState, Loaded } from './states';
import { Panel } from './ui';

export function ActivityList({ entityType, entityId }: { entityType: string; entityId: string }) {
  const query = useItem<Activity[]>('/activity', { entity_type: entityType, entity_id: entityId });
  return (
    <Panel title="Activity history" flush>
      <Loaded query={query}>
        {(rows) =>
          rows.length === 0 ? (
            <EmptyState title="No activity yet" />
          ) : (
            <ul>
              {rows.map((row) => (
                <li key={row.id} className="border-b border-border px-4 py-2 last:border-0">
                  <p>{row.summary}</p>
                  <p className="text-xs text-muted">
                    {row.actor_name ?? 'System'} · {formatDateTime(row.created_at)}
                  </p>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
    </Panel>
  );
}
