import { expect, type Page, test } from '@playwright/test';

/**
 * The journey a distributor makes: register, import invoices, work a dispute, record a promise and a
 * payment, and check the figures. Every run creates its own organisation.
 */

const PASSWORD = 'correct-horse-battery-1';
const stamp = Date.now();
const email = `owner${stamp}@e2e.example.com`;
const shots = process.env.E2E_SHOTS;

const today = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());

function watchForErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(`pageerror: ${error.message}`));
  page.on('console', (message) => {
    // A signed-out visitor's silent refresh is expected to return 401.
    if (message.type() === 'error' && !message.text().includes('401')) errors.push(message.text());
  });
  page.on('response', (response) => {
    if (response.status() >= 500) errors.push(`${response.status()} ${response.url()}`);
  });
  return errors;
}

async function shot(page: Page, name: string) {
  if (shots) await page.screenshot({ path: `${shots}/${name}.png`, fullPage: true });
}

const dialog = (page: Page) => page.getByRole('dialog').last();

test('a distributor imports, disputes, follows up and reconciles', async ({ page }) => {
  const errors = watchForErrors(page);

  await page.goto('/register');
  await page.getByLabel(/your name/i).fill('Priya Owner');
  await page.getByLabel(/work email/i).fill(email);
  await page.getByLabel(/^password/i).fill(PASSWORD);
  await page.getByRole('button', { name: 'Create account' }).click();
  await page.getByLabel(/business name/i).fill('Gupta Electricals');
  await page.getByRole('button', { name: 'Create organisation' }).click();
  await expect(page.getByText('Needs attention')).toBeVisible();

  // Import: one part-paid invoice, one current, one bad row.
  await page.goto('/invoices/import');
  const csv = [
    'customer_name,invoice_number,invoice_date,due_date,total_amount,outstanding_amount',
    'Sharma Traders,GE-101,01-09-2026,01-10-2026,"1,00,000.00",75000',
    `Verma Hardware,GE-102,${today()},,23600,`,
    ',BAD-1,xx,,1,',
  ].join('\n');
  await page.getByLabel('CSV file').setInputFiles({
    name: 'tally.csv', mimeType: 'text/csv', buffer: Buffer.from(csv),
  });
  await page.getByRole('button', { name: 'Preview' }).click();
  await expect(page.getByText(/row errors/i).first()).toBeVisible();
  await shot(page, '01-import-preview');
  await page.getByRole('button', { name: 'Import 2 invoices' }).click();
  await dialog(page).getByRole('button', { name: 'Import', exact: true }).click();
  await expect(page.getByText(/created 2 invoices and 2 customers/i).first()).toBeVisible();

  // Dispute part of the overdue invoice; the rest stays collectible.
  await page.goto('/invoices');
  await page.getByRole('link', { name: 'GE-101' }).click();
  await page.getByRole('button', { name: 'Raise dispute' }).click();
  await dialog(page).getByLabel(/disputed amount/i).fill('15000');
  await dialog(page).getByLabel(/what does the customer say/i).fill('Received 80 of 100 pieces');
  await dialog(page).getByRole('button', { name: 'Raise dispute' }).click();
  await expect(page.getByRole('heading', { name: 'Quantity mismatch dispute' })).toBeVisible();
  await page.getByLabel(/attach a file/i).setInputFiles({
    name: 'challan.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4 e2e'),
  });
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download challan.pdf' }).click();
  expect((await download).suggestedFilename()).toBe('challan.pdf');
  await shot(page, '02-dispute');

  await page.getByRole('link', { name: /GE-101/ }).first().click();
  await expect(page.getByText('₹60,000.00').first()).toBeVisible(); // collectible
  await page.getByRole('button', { name: 'Record promise' }).click();
  await dialog(page).getByLabel(/promised amount/i).fill('60000');
  await dialog(page).getByRole('button', { name: 'Record promise' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await shot(page, '03-invoice');

  // Receive part of the money against it.
  await page.getByRole('link', { name: 'Record payment' }).click();
  await page.getByLabel(/amount received/i).fill('40000');
  await page.getByRole('button', { name: 'Allocate oldest first' }).click();
  await shot(page, '04-record-payment');
  await page.getByRole('button', { name: 'Record payment' }).click();
  await expect(dialog(page).getByRole('link', { name: 'GE-101' })).toBeVisible();

  // The dashboard agrees: 75,000 + 23,600 - 40,000 outstanding, 40,000 collected.
  await page.goto('/');
  await expect(page.getByText('₹58,600.00').first()).toBeVisible();
  await expect(page.getByText('₹40,000.00').first()).toBeVisible();
  await expect(page.locator('.recharts-surface').first()).toBeVisible();
  await shot(page, '05-dashboard');

  await page.goto('/reports?report=outstanding');
  await expect(page.getByRole('cell', { name: 'GE-101' })).toBeVisible();
  const exported = page.waitForEvent('download');
  await page.getByRole('button', { name: /export csv/i }).click();
  expect((await exported).suggestedFilename()).toBe('collectflow-outstanding.csv');

  // A reload keeps the session through the refresh cookie.
  await page.reload();
  await expect(page.getByRole('cell', { name: 'GE-101' })).toBeVisible();

  // Phone width: navigation moves into a drawer and nothing scrolls sideways.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.getByText('Needs attention')).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  await shot(page, '06-mobile');

  expect(errors).toEqual([]);
});

test('an invited read-only member can look but not change', async ({ page, browser }) => {
  const errors = watchForErrors(page);
  await page.goto('/login');
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/^password/i).fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByText('Needs attention')).toBeVisible();

  await page.goto('/team');
  await page.getByRole('button', { name: /invite member/i }).click();
  await dialog(page).getByLabel(/^name/i).fill('Ravi Reader');
  await dialog(page).getByLabel(/^email/i).fill(`reader${stamp}@e2e.example.com`);
  await dialog(page).getByLabel(/^role/i).selectOption('read_only');
  await dialog(page).getByRole('button', { name: 'Send invitation' }).click();
  const link = await dialog(page).getByLabel('Invitation link').inputValue();

  const context = await browser.newContext();
  const reader = await context.newPage();
  await reader.goto(link);
  await reader.getByLabel(/choose your password/i).fill(PASSWORD);
  await reader.getByLabel(/repeat/i).fill(PASSWORD);
  await reader.getByRole('button', { name: 'Accept and sign in' }).click();
  await expect(reader.getByText('Needs attention')).toBeVisible();
  await expect(reader.getByRole('link', { name: 'Team' })).toBeVisible();
  await reader.goto('/invoices');
  await expect(reader.getByRole('link', { name: 'GE-101' })).toBeVisible();
  await expect(reader.getByRole('link', { name: /new invoice/i })).toHaveCount(0);
  await reader.goto('/payments/new');
  await expect(reader.getByText('You do not have access to this')).toBeVisible();
  await context.close();

  expect(errors).toEqual([]);
});
