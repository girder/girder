import { expect, Page, test } from '@playwright/test';

import { setupServer } from '../server';
import { createUser, waitForDialog } from '../util';

const goToPrivateFolder = async (page: Page) => {
  await page.locator('#g-app-header-container').getByText('admin').click();
  await page.locator('a.g-my-folders').click();
  await page.locator('a.g-folder-list-link', { hasText: 'Private' }).click();
  await expect(page.locator('.g-folder-actions-button:visible')).toHaveCount(1);
};

test.describe('Test the local checkout menu entry in the classic style', () => {
  setupServer();

  test('the entry is a list item in the folder actions menu', async ({ page }) => {
    await createUser(page, 'admin');
    await goToPrivateFolder(page);

    // The entry is added once the plugin settings have been fetched
    await expect(page.locator('.g-folder-actions-menu>li>a.g-local-checkout')).toHaveCount(1);
    await expect(page.locator('.g-local-checkout')).toBeHidden();
    await page.locator('.g-folder-actions-button:visible').click();
    await expect(page.locator('.g-folder-actions-menu>li>a.g-local-checkout')).toBeVisible();
    await page.locator('.g-folder-actions-menu a.g-local-checkout').click();
    await waitForDialog(page);
    await expect(page.locator('#g-dialog-container .modal-title')).toHaveText(/Make files local/);
  });
});

test.describe('Test the local checkout menu entry in the htk style', () => {
  setupServer();

  test('the entry is inside the folder actions menu', async ({ page }) => {
    await createUser(page, 'admin');
    const girderToken = await page.evaluate(() => window.localStorage.getItem('girderToken'));
    const resp = await page.request.put(new URL('/api/v1/system/setting', page.url()).toString(), {
      headers: { 'Girder-Token': girderToken! },
      form: { key: 'core.ui_style', value: 'htk' },
    });
    expect(resp.ok()).toBeTruthy();
    await page.reload();
    await expect(page.locator('html')).toHaveClass(/g-ui-htk/);

    await goToPrivateFolder(page);
    // The htk menu holds its links directly, so the entry must not be
    // wrapped in a list item or fall outside the menu
    await expect(page.locator('.g-folder-actions-menu>a.g-local-checkout')).toHaveCount(1);
    await expect(page.locator('li>a.g-local-checkout')).toHaveCount(0);
    await expect(page.locator('.g-local-checkout')).toBeHidden();
    await page.locator('.g-folder-actions-button:visible').click();
    await expect(page.locator('.g-folder-actions-menu a.g-local-checkout')).toBeVisible();
    await page.locator('.g-folder-actions-menu a.g-local-checkout').click();
    await waitForDialog(page);
    await expect(page.locator('#g-dialog-container .modal-title')).toHaveText(/Make files local/);
  });
});
