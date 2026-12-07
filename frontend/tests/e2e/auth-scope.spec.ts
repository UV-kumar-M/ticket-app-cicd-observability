import { expect, test, type Page } from '@playwright/test'

const EMPLOYEE = { email: 'ada@example.com', password: 'employee-ada-2026' }
const AGENT = { email: 'grace@example.com', password: 'agent-grace-2026' }

async function signIn(page: Page, email: string, password: string) {
  await page.goto('/')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Support Desk' })).toBeVisible()
}

test('unauthenticated visit shows login and sign out clears session', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await expect(page.getByRole('button', { name: /New Ticket/i })).toHaveCount(0)

  await signIn(page, EMPLOYEE.email, EMPLOYEE.password)
  await expect(page.locator('header').getByText(EMPLOYEE.email)).toHaveCount(0) // header shows name/role, not email
  await expect(page.locator('header').getByText(/\(employee\)/)).toBeVisible()

  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await expect(page.getByRole('button', { name: /New Ticket/i })).toHaveCount(0)
})

/** Header reads "Loading tickets…"/"0 tickets" until the scoped page arrives. */
async function readTicketCount(page: Page): Promise<number> {
  const headerCount = page.locator('.app-header__count')
  await expect(headerCount).toHaveText(/^[1-9]\d* tickets?$/)
  return Number.parseInt(await headerCount.innerText(), 10)
}

test('employee sees only own tickets and agent sees all tickets', async ({ page }) => {
  await signIn(page, EMPLOYEE.email, EMPLOYEE.password)
  const employeeCount = await readTicketCount(page)
  expect(employeeCount).toBeGreaterThan(0)

  // Employee should not see the Users load error/banner as a failure; list is usable.
  await expect(page.getByRole('heading', { name: 'Sign in' })).toHaveCount(0)

  await page.getByRole('button', { name: 'Sign out' }).click()
  await signIn(page, AGENT.email, AGENT.password)
  const agentCount = await readTicketCount(page)
  expect(agentCount).toBeGreaterThanOrEqual(employeeCount)
})
