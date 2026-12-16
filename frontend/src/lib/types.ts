/** Mirrors the backend response schemas. Money is always a decimal string. */
export type Money = string;

export interface Membership {
  organization_id: string;
  organization_name: string;
  role: string;
  role_name: string;
  permissions: string[];
}
export interface Me {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  memberships: Membership[];
}
export interface Session {
  access_token: string;
  user: { id: string; email: string; full_name: string; phone: string | null };
}
export interface Organization {
  id: string;
  name: string;
  gstin: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  timezone: string;
}
export interface Member {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  role_name: string;
  is_active: boolean;
  pending: boolean;
}
export interface Role {
  code: string;
  name: string;
  permissions: string[];
}
export interface Customer {
  id: string;
  name: string;
  contact_name: string | null;
  gstin: string | null;
  phone: string | null;
  email: string | null;
  billing_address: string | null;
  payment_terms_days: number;
  credit_limit: Money | null;
  notes: string | null;
  archived: boolean;
  outstanding: Money;
  overdue: Money;
  disputed: Money;
}
export interface Invoice {
  id: string;
  customer_id: string;
  customer_name: string;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  total_amount: Money;
  amount_paid: Money;
  amount_adjusted: Money;
  balance: Money;
  disputed_amount: Money;
  collectible_amount: Money;
  status: string;
  is_overdue: boolean;
  days_overdue: number;
  has_open_dispute: boolean;
  ageing_bucket: string;
  lifecycle: string;
  notes: string | null;
}
export interface InvoiceDetail extends Invoice {
  items: { description: string; quantity: string; unit_price: Money; line_total: Money }[];
  payments: {
    payment_id: string;
    amount: Money;
    received_on: string;
    method: string;
    reference: string | null;
    reversed_at: string | null;
  }[];
  adjustments: {
    id: string;
    kind: string;
    amount: Money;
    reference: string | null;
    note: string | null;
    created_at: string;
    reversed_at: string | null;
    reversal_reason: string | null;
  }[];
}
export interface Payment {
  id: string;
  customer_id: string;
  customer_name: string;
  amount: Money;
  received_on: string;
  method: string;
  reference: string | null;
  notes: string | null;
  allocated_amount: Money;
  unallocated_amount: Money;
  allocations: { invoice_id: string; invoice_number: string; amount: Money }[];
  created_at: string;
  reversed_at: string | null;
  reversal_reason: string | null;
}
export interface Dispute {
  id: string;
  customer_id: string;
  customer_name: string;
  invoice_id: string;
  invoice_number: string;
  invoice_balance: Money;
  category: string;
  disputed_amount: Money;
  explanation: string;
  status: string;
  assigned_to: string | null;
  assigned_name: string | null;
  resolution_notes: string | null;
  resolved_at: string | null;
  created_at: string;
}
export interface Attachment {
  id: string;
  filename: string;
  content_type: string;
  size: number;
  created_at: string;
}
export interface DisputeDetail extends Dispute {
  comments: { id: string; author_name: string; body: string; created_at: string }[];
  attachments: Attachment[];
}
export interface Followup {
  id: string;
  customer_id: string;
  customer_name: string;
  customer_phone: string | null;
  invoice_id: string | null;
  invoice_number: string | null;
  assigned_to: string;
  assigned_name: string;
  due_on: string;
  channel: string;
  notes: string | null;
  customer_response: string | null;
  status: string;
  is_overdue: boolean;
  completed_at: string | null;
}
export interface PaymentPromise {
  id: string;
  customer_id: string;
  customer_name: string;
  invoice_id: string;
  invoice_number: string;
  amount: Money;
  promised_date: string;
  employee_id: string;
  employee_name: string;
  status: string;
  note: string | null;
  received_since_promise: Money;
  is_past_due: boolean;
  needs_review: boolean;
  created_at: string;
}
export interface Activity {
  id: string;
  action: string;
  summary: string;
  changes: Record<string, unknown> | null;
  actor_name: string | null;
  created_at: string;
}
export interface Notification {
  id: string;
  kind: string;
  title: string;
  link: string;
  read_at: string | null;
  created_at: string;
}
export interface DashboardSummary {
  outstanding: Money;
  overdue: Money;
  disputed: Money;
  promised: Money;
  collected: Money;
  overdue_invoices: number;
  customers_with_missed_promises: number;
  overdue_followups: number;
  period_from: string;
  period_to: string;
}
export interface AgeingBucket {
  bucket: string;
  amount: Money;
  count: number;
}
export interface MonthTotal {
  month: string;
  amount: Money;
}
export interface CategoryTotal {
  category: string;
  count: number;
  amount: Money;
}
export interface Performance {
  user_id: string;
  name: string;
  recovered: Money;
  promises_made: number;
  promises_kept: number;
  promises_missed: number;
  followups_done: number;
  followups_open: number;
  open_disputes: number;
}
export interface Report {
  columns: { key: string; label: string; type: 'text' | 'money' | 'date' | 'number' }[];
  rows: Record<string, string | number | null>[];
  totals: Record<string, string | number>;
  /** Rows were cut short; totals and CSV still cover everything. */
  truncated: boolean;
}
export interface ImportPreview {
  job_id: string;
  total_rows: number;
  valid_rows: number;
  errors: { row: number; field: string; message: string }[];
  preview: {
    row: number;
    customer_name: string;
    invoice_number: string;
    invoice_date: string;
    due_date: string;
    total_amount: Money;
    outstanding_amount: Money;
  }[];
  new_customers: string[];
}
export interface ImportResult {
  created_invoices: number;
  created_customers: number;
  opening_balances: number;
}
export interface Classification {
  id: string;
  customer_id: string;
  invoice_id: string | null;
  input_text: string;
  output: {
    category: string;
    dispute_category: string | null;
    claimed_received_quantity: string | null;
    claimed_invoice_quantity: string | null;
    promised_amount: string | null;
    promised_date: string | null;
    payment_status: string;
    summary: string;
    suggested_action: string;
    confidence: number;
  };
  status: string;
  low_confidence: boolean;
  warnings: string[];
  created_at: string;
}
export interface PageMeta {
  page: number;
  page_size: number;
  total: number;
}
export interface Paged<T> {
  data: T[];
  meta: PageMeta;
}
export interface Invited extends Member {
  /** Only for brand-new accounts; existing accounts receive the link by email. */
  invite_url: string | null;
  emailed: boolean;
}
