import { PageHeader } from '../../components/ui';
import { DisputeList } from './DisputeList';

export default function DisputesPage() {
  return (
    <>
      <PageHeader title="Disputes" meta="Raise a new dispute from its invoice." />
      <DisputeList />
    </>
  );
}
