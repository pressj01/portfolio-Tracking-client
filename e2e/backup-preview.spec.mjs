import { test, expect } from '@playwright/test'

test('restore requires a verified preview and identifies affected profiles', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('portfolio-tracker-not-financial-advice-v1', 'accepted'))
  const filename = 'portfolio_backup_p1_20260101_120000.db'
  await page.route('**/api/import/backups?*', route => route.fulfill({
    json: { backups: [{ filename, profile_label: 'Main', label: 'Jan 1', size_mb: 2 }] },
  }))
  let damaged = true
  await page.route('**/api/import/restore/preview?*', route => route.fulfill({
    status: damaged ? 422 : 200,
    json: damaged ? { error: 'Verification failed' } : {
      review_id: 'reviewed', last_verified: '2026-01-01T12:00:00Z',
      current: { portfolios: 1, holdings: 2, transactions: 3,
        profiles: [{ id: 1, name: 'Main', holdings: 2, transactions: 3 }] },
      backup: { portfolios: 1, holdings: 4, transactions: 9,
        profiles: [{ id: 2, name: 'Retirement', holdings: 4, transactions: 9 }] },
    },
  }))
  let submitted
  await page.route('**/api/import/restore?*', route => {
    submitted = route.request().postDataJSON()
    return route.fulfill({ json: { recovery: 'before_restore.db' } })
  })
  await page.goto('/#/import')
  const preview = page.locator('.database-backups').getByRole('button', { name: 'Preview' })
  await preview.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('alert')).toHaveText('Verification failed')
  const restore = dialog.getByRole('button', { name: 'Restore all profiles' })
  await expect(restore).toHaveCount(0)
  await dialog.getByText('Cancel').click()
  damaged = false
  await preview.click()
  await expect(dialog.getByText(/Integrity check passed/)).toBeVisible()
  await expect(dialog.getByRole('row', { name: /Main/ })).toContainText('Remove')
  await expect(dialog.getByRole('row', { name: /Retirement/ })).toContainText('Add')
  expect(submitted).toBeUndefined()
  await restore.click()
  await expect(dialog.getByRole('status')).toContainText('before_restore.db')
  expect(submitted).toEqual({ filename, review_id: 'reviewed' })
})
