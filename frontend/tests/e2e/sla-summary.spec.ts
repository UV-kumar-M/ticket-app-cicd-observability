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

async function createTicket(page: Page, title: string, priority: 'critical' | 'high' | 'medium' | 'low') {
  await page.getByRole('button', { name: /New Ticket/i }).click()
  const dialog = page.getByRole('dialog', { name: 'New ticket' })
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('Title').fill(title)
  await dialog.getByLabel('Description').fill(`E2E summary description for ${title}`)
  await dialog.getByLabel('Priority').selectOption(priority)
  await dialog.getByRole('button', { name: 'Create ticket' }).click()
  await expect(dialog).toBeHidden()
}

async function readSummaryCount(page: Page, label: string): Promise<number> {
  const card = page.locator('.sla-summary__item').filter({ has: page.getByText(label, { exact: true }) })
  const text = await card.locator('dd').innerText()
  return Number.parseInt(text.trim(), 10)
}

test('SLA summary is role-scoped and partition-consistent', async ({ page }) => {
  const stamp = Date.now()
  await signIn(page, EMPLOYEE.email, EMPLOYEE.password)

  const summary = page.locator('.sla-summary')
  await expect(summary.getByRole('heading', { name: 'SLA summary' })).toBeVisible()
  await expect(summary.getByText('Total')).toBeVisible()

  const beforeTotal = await readSummaryCount(page, 'Total')
  const beforeDueSoon = await readSummaryCount(page, 'Due soon')

  const title = `Summary employee ${stamp}`
  await createTicket(page, title, 'critical')

  await expect(summary.locator('dd').first()).not.toHaveText(String(beforeTotal))
  const employeeTotal = await readSummaryCount(page, 'Total')
  const employeeOverdue = await readSummaryCount(page, 'Overdue')
  const employeeDueSoon = await readSummaryCount(page, 'Due soon')
  const employeeOnTrack = await readSummaryCount(page, 'On track')
  expect(employeeTotal).toBe(beforeTotal + 1)
  expect(employeeDueSoon).toBe(beforeDueSoon + 1)
  expect(employeeTotal).toBe(employeeOverdue + employeeDueSoon + employeeOnTrack)
  await expect(page.locator('.sla-badge--due_soon', { hasText: 'Due soon' }).first()).toBeVisible()

  // Employee sees own tickets only; the list total text should match summary total.
  await expect(page.getByText(new RegExp(`^${employeeTotal} tickets?`))).toBeVisible()

  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()

  await signIn(page, AGENT.email, AGENT.password)
  await expect(summary.getByRole('heading', { name: 'SLA summary' })).toBeVisible()

  const agentTotal = await readSummaryCount(page, 'Total')
  const agentOverdue = await readSummaryCount(page, 'Overdue')
  const agentDueSoon = await readSummaryCount(page, 'Due soon')
  const agentOnTrack = await readSummaryCount(page, 'On track')
  expect(agentTotal).toBe(agentOverdue + agentDueSoon + agentOnTrack)

  // Agent scope includes all tickets, so should be >= employee scope.
  expect(agentTotal).toBeGreaterThanOrEqual(employeeTotal)
  await expect(page.getByText(new RegExp(`^${agentTotal} tickets?`))).toBeVisible()
})
