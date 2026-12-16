import { z } from 'zod';
import type { FieldSpec } from '../../components/SchemaForm';
import type { Organization } from '../../lib/types';
import { gstin, optional, optionalEmail, required } from '../../lib/validation';

export const orgSchema = z.object({
  name: required(160),
  gstin,
  phone: optional(32),
  email: optionalEmail,
  address: optional(1000),
  timezone: required(64),
});

const TIMEZONES = ['Asia/Kolkata', 'Asia/Dubai', 'Asia/Kathmandu', 'Asia/Dhaka', 'Asia/Colombo', 'Asia/Singapore', 'UTC'];

export function orgFields(current = 'Asia/Kolkata'): FieldSpec[] {
  const zones = TIMEZONES.includes(current) ? TIMEZONES : [current, ...TIMEZONES];
  return [
    { name: 'name', label: 'Business name', required: true, wide: true },
    { name: 'gstin', label: 'GSTIN' },
    { name: 'phone', label: 'Phone' },
    { name: 'email', label: 'Email', type: 'email' },
    { name: 'timezone', label: 'Time zone', type: 'select', options: zones.map((zone) => ({ value: zone, label: zone })) },
    { name: 'address', label: 'Address', type: 'textarea' },
  ];
}

export const orgDefaults = (org?: Organization) => ({
  name: org?.name ?? '',
  gstin: org?.gstin ?? '',
  phone: org?.phone ?? '',
  email: org?.email ?? '',
  address: org?.address ?? '',
  timezone: org?.timezone ?? 'Asia/Kolkata',
});
