import { Plus } from 'lucide-react';
import { useState } from 'react';
import { useAuth } from '../../app/authContext';
import { Button, PageHeader } from '../../components/ui';
import { FollowupList } from './FollowupList';
import { FollowupFormModal } from './FollowupModals';

export default function FollowupsPage() {
  const { can } = useAuth();
  const [adding, setAdding] = useState(false);
  return (
    <>
      <PageHeader
        title="Follow-ups"
        actions={
          can('followups:write') && (
            <Button variant="primary" onClick={() => setAdding(true)}>
              <Plus className="size-4" aria-hidden /> New follow-up
            </Button>
          )
        }
      />
      <FollowupList />
      {adding && <FollowupFormModal onClose={() => setAdding(false)} />}
    </>
  );
}
