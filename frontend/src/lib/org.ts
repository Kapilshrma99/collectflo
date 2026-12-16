import { useAuth } from '../app/authContext';
import { todayIn } from './format';
import { useItem } from './query';
import type { Member, Organization } from './types';

export function useOrganization() {
  const { membership } = useAuth();
  return useItem<Organization>('/organizations/current', undefined, Boolean(membership));
}

/** "Today" is the organisation's local date, as on the server. */
export function useToday() {
  return todayIn(useOrganization().data?.timezone);
}

/** Active team members as <select> options, keyed by user id. */
export function useMemberOptions() {
  const { can } = useAuth();
  const query = useItem<Member[]>('/users', undefined, can('members:read'));
  return (query.data ?? [])
    .filter((m) => m.is_active)
    .map((m) => ({ value: m.user_id, label: m.full_name }));
}

