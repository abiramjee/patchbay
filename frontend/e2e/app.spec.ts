import AxeBuilder from '@axe-core/playwright'
import { expect, Page, test } from '@playwright/test'
import { execFileSync } from 'node:child_process'

async function accessible(page: Page, label: string) {
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${label}: ${v.id} ${v.nodes[0]?.target}`)).toEqual([])
}

test('register, index a repository, explore it, sign out', async ({ page }, info) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  const zip = info.outputPath('shop.zip')
  execFileSync('python3', ['e2e/make_zip.py', zip])

  await page.goto('/')
  await accessible(page, 'landing')
  await page.getByLabel('Email').fill('e2e@example.com')
  await page.getByLabel(/Password/).fill('a-long-test-password')
  await page.getByRole('button', { name: 'Create account' }).click()

  await page.getByLabel('Name').fill('shop')
  await page.getByLabel(/Zip file/).setInputFiles(zip)
  await page.getByRole('button', { name: 'Index repository' }).click()
  await expect(page.getByRole('heading', { name: 'shop' })).toBeVisible()
  await accessible(page, 'overview')

  await page.getByRole('button', { name: 'Search', exact: true }).first().click()
  await page.getByLabel(/Search the code/).fill('verify password')
  await page.locator('form').filter({ has: page.getByLabel(/Search the code/) }).getByRole('button').click()
  await expect(page.getByRole('heading', { name: /auth\.py/ })).toBeVisible()
  await accessible(page, 'search')

  await page.getByRole('button', { name: 'Ask', exact: true }).first().click()
  await page.getByLabel('Ask about this repository').fill('where is the password checked')
  await page.locator('form').filter({ has: page.getByLabel('Ask about this repository') }).getByRole('button').click()
  await expect(page.getByText('Retrieval only')).toBeVisible()

  await page.getByRole('button', { name: 'Dependency map' }).click()
  await expect(page.locator('.react-flow__node')).toHaveCount(2)
  await expect(page.locator('.react-flow__edge')).toHaveCount(1)

  await page.getByRole('button', { name: /theme/ }).click()
  await accessible(page, 'other theme')
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: /Create an account|Sign in/ })).toBeVisible()
  expect(errors).toEqual([])
})

test('works on a phone-sized screen without sideways scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 740 })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
})
