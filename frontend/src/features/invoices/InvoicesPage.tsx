import { Plus, Upload } from 'lucide-react';
import { useAuth } from '../../app/authContext';
import { ButtonLink, PageHeader } from '../../components/ui';
import { InvoiceList } from './InvoiceList';

export default function InvoicesPage() {
  const { can } = useAuth();
  return (
    <>
      <PageHeader
        title="Invoices"
        actions={
          can('invoices:write') && (
            <>
              <ButtonLink to="/invoices/import">
                <Upload className="size-4" aria-hidden /> Import CSV
              </ButtonLink>
              <ButtonLink variant="primary" to="/invoices/new">
                <Plus className="size-4" aria-hidden /> New invoice
              </ButtonLink>
            </>
          )
        }
      />
      <InvoiceList />
    </>
  );
}
