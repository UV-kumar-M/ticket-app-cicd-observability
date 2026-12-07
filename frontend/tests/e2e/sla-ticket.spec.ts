import { expect, test, type Page } from '@playwright/test'

const EMPLOYEE = { email: 'ada@example.com', password: 'employee-ada-2026' }

async function signIn(page: Page, email: string, password: string) {
  await page.goto('/')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Support Desk' })).toBeVisible()
}

async function createTicket(page: Page, title: string, priority: 'critical' | 'high' | 'medium' | 'low') {
  await page.getByRole('button', { name: /New Ticket/i }).click()
  const dialog = page.getByRole('dialog', { name: 'New ticket' })
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('Title').fill(title)
  await dialog.getByLabel('Description').fill(`E2E description for ${title}`)
  await dialog.getByLabel('Priority').selectOption(priority)
  await dialog.getByRole('button', { name: 'Create ticket' }).click()
  await expect(dialog).toBeHidden()
}

const TICKET_PAGE_SIZE = 10

async function readTicketTotal(page: Page): Promise<number> {
  const headerCount = page.locator('.app-header__count')
  // The header reads "Loading tickets…" (no digits) until a page arrives.
  await expect(headerCount).toHaveText(/^[1-9]\d* tickets?$/)
  return Number.parseInt(await headerCount.innerText(), 10)
}

/**
 * Tickets are ordered by ascending id with a fixed page size, so a newly
 * created (highest-id) ticket is on the last page once the list overflows a
 * page. Page forward to the last page before asserting on the list.
 */
async function goToLastTicketPage(page: Page, total: number) {
  const paginationStatus = page.locator('.pagination__status')
  const lastPage = Math.max(1, Math.ceil(total / TICKET_PAGE_SIZE))
  // The footer is only rendered once the list has finished loading.
  await expect(paginationStatus).toHaveText(`Page 1 of ${lastPage}`)
  for (let target = 2; target <= lastPage; target += 1) {
    await page.getByRole('button', { name: 'Next page of tickets' }).click()
    await expect(paginationStatus).toHaveText(`Page ${target} of ${lastPage}`)
  }
}

test('employee can create tickets and see SLA due date and badge in list/detail', async ({ page }) => {
  const stamp = Date.now()
  const criticalTitle = `E2E critical ${stamp}`
  const highTitle = `E2E high ${stamp}`

  await signIn(page, EMPLOYEE.email, EMPLOYEE.password)
  const headerCount = page.locator('.app-header__count')
  const totalBefore = await readTicketTotal(page)

  await createTicket(page, criticalTitle, 'critical')

  // SC-002: badge visible within 2 seconds of detail render.
  const start = Date.now()
  const detail = page.locator('.workspace__detail')
  await expect(detail.getByRole('heading', { name: criticalTitle })).toBeVisible()
  const criticalBadge = detail.getByLabel(/SLA (Overdue|Due soon|On track)/)
  await expect(criticalBadge).toBeVisible()
  const elapsedMs = Date.now() - start
  expect(elapsedMs).toBeLessThan(2000)

  await expect(detail.getByText('SLA due')).toBeVisible()
  await expect(detail.locator('time').filter({ hasText: /:/ }).first()).toBeVisible()

  // The create should refresh the list and bump the scoped total.
  await expect(headerCount).toHaveText(new RegExp(`^${totalBefore + 1} tickets?$`))

  await createTicket(page, highTitle, 'high')
  await expect(detail.getByRole('heading', { name: highTitle })).toBeVisible()
  await expect(detail.getByLabel(/SLA (Overdue|Due soon|On track)/)).toBeVisible()
  await expect(detail.getByText('SLA due')).toBeVisible()

  // Wait for the second create to land in the list, then show the new ticket
  // (ascending id order means it is on the last page once the list overflows).
  const total = totalBefore + 2
  await expect(headerCount).toHaveText(new RegExp(`^${total} tickets?$`))

  // List shows SLA badge and due date for selected/visible ticket.
  const list = page.locator('.workspace__master')
  await goToLastTicketPage(page, total)
  await expect(list.getByRole('button', { name: new RegExp(highTitle) })).toBeVisible()
  await expect(list.getByText(/Due /).first()).toBeVisible()
  await expect(list.locator('[data-sla-state]').first()).toBeVisible()

  // Sign out for cleanliness.
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
})
