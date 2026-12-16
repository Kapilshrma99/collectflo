import { Plus } from 'lucide-react';
import { useAuth } from '../../app/authContext';
import { ButtonLink, PageHeader } from '../../components/ui';
import { PaymentList } from './PaymentList';

export default function PaymentsPage() {
  const { can } = useAuth();
  return (
    <>
      <PageHeader
        title="Payments"
        actions={
          can('payments:write') && (
            <ButtonLink variant="primary" to="/payments/new">
              <Plus className="size-4" aria-hidden /> Record payment
            </ButtonLink>
          )
        }
      />
      <PaymentList />
    </>
  );
}
