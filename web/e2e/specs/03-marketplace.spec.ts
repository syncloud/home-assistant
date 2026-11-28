import { test, expect } from '@playwright/test'
import { login } from '../helpers/auth'
import { shoot } from '../helpers/screenshot'

const baseURL = `https://home-assistant.${process.env.PLAYWRIGHT_DOMAIN}`
const username = process.env.PLAYWRIGHT_USER!
const password = process.env.PLAYWRIGHT_PASSWORD!

test('built-in Marketplace is available', async ({ page }, info) => {
  test.setTimeout(600_000)
  await expect(async () => {
    await login(page, baseURL, username, password)
  }).toPass({ timeout: 300_000, intervals: [5_000] })
  await page.goto(`${baseURL}/config/dashboard`, { waitUntil: 'domcontentloaded' })
  const marketplace = page.getByText('Marketplace', { exact: true }).first()
  await expect(marketplace).toBeVisible({ timeout: 60_000 })
  await marketplace.click()
  await expect(page).toHaveURL(/\/marketplace/, { timeout: 30_000 })
  await expect(page.getByText('Installed', { exact: true }).first()).toBeVisible({ timeout: 60_000 })
  await shoot(page, info, 'marketplace')
})
