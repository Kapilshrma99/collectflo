import { useNavigate } from 'react-router-dom';
import { ListTable, type Column } from '../../components/DataTable';
import { CheckFilter, FilterBar } from '../../components/filters';
import { Button, PageHeader } from '../../components/ui';
import { api } from '../../lib/api';
import { formatDateTime } from '../../lib/format';
import { useAction, useList } from '../../lib/query';
import type { Notification } from '../../lib/types';
import { useUrlState } from '../../lib/url';

export default function NotificationsPage() {
  const url = useUrlState();
  const navigate = useNavigate();
  const query = useList<Notification>('/notifications', {
    page: url.page,
    unread: url.get('unread') === 'true',
  });
  const read = useAction((id: string) => api(`/notifications/${id}/read`, { method: 'POST' }));
  const readAll = useAction(() => api('/notifications/read-all', { method: 'POST' }), {
    success: 'All notifications marked read',
  });

  const open = (n: Notification) => {
    if (!n.read_at) read.mutate(n.id);
    // Only in-app paths are followed.
    if (n.link.startsWith('/') && !n.link.startsWith('//')) navigate(n.link);
  };

  const columns: Column<Notification>[] = [
    {
      header: 'Notification',
      render: (n) => (
        <button
          type="button"
          className={`text-left text-navy-700 underline ${n.read_at ? '' : 'font-semibold'}`}
          onClick={() => open(n)}
        >
          {n.title}
        </button>
      ),
    },
    { header: 'When', render: (n) => formatDateTime(n.created_at) },
    {
      header: 'State',
      render: (n) =>
        n.read_at ? (
          <span className="text-muted">Read</span>
        ) : (
          <Button small onClick={() => read.mutate(n.id)}>
            Mark read
          </Button>
        ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Notifications"
        actions={
          <Button busy={readAll.isPending} onClick={() => readAll.mutate()}>
            Mark all read
          </Button>
        }
      />
      <FilterBar>
        <CheckFilter name="unread" label="Unread only" />
      </FilterBar>
      <ListTable
        caption="Notifications"
        query={query}
        columns={columns}
        rowKey={(n) => n.id}
        empty={<p>Assignments, due follow-ups and missed promises show up here.</p>}
      />
    </>
  );
}
