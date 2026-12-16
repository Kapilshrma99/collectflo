import { Plus } from 'lucide-react';
import { useState } from 'react';
import { useAuth } from '../../app/authContext';
import { Button, PageHeader } from '../../components/ui';
import { PromiseList } from './PromiseList';
import { PromiseFormModal } from './PromiseModals';

export default function PromisesPage() {
  const { can } = useAuth();
  const [adding, setAdding] = useState(false);
  return (
    <>
      <PageHeader
        title="Payment promises"
        actions={
          can('followups:write') && (
            <Button variant="primary" onClick={() => setAdding(true)}>
              <Plus className="size-4" aria-hidden /> New promise
            </Button>
          )
        }
      />
      <PromiseList />
      {adding && <PromiseFormModal onClose={() => setAdding(false)} />}
    </>
  );
}
