import { expect, test } from '@playwright/test';

import { setupServer } from '../server';
import { createUser, waitForIdlePage } from '../util';

test.describe('Test the system configuration page', () => {
  setupServer();

  test('toggles and saves the collection creation policy', async ({ page }) => {
    await createUser(page, 'admin');

    await page.getByRole('link', { name: ' Admin console' }).click();
    await page.locator('a.g-server-config').click();

    const toggle = page.locator('.g-setting-switch');
    const accessWidget = page.locator('.g-collection-create-policy-container .access-widget-container');
    await expect(toggle).not.toBeChecked();
    await expect(accessWidget).toBeEmpty();

    // Turning the policy on shows the access widget.
    await page.locator('.g-toggle').click();
    await expect(toggle).toBeChecked();
    await expect(accessWidget).not.toBeEmpty();

    await page.locator('.g-submit-settings').click();
    await waitForIdlePage(page);

    const girderToken = await page.evaluate(() => window.localStorage.getItem('girderToken'));
    const resp = await page.request.get(new URL('/api/v1/system/setting', page.url()).toString(), {
      headers: { 'Girder-Token': girderToken! },
      params: { key: 'core.collection_create_policy' },
    });
    expect(resp.ok()).toBeTruthy();
    expect((await resp.json()).open).toBe(true);

    // The saved state is restored when the page is reloaded.
    await page.reload();
    await expect(toggle).toBeChecked();
    await expect(accessWidget).not.toBeEmpty();

    // Turning the policy off removes the access widget.
    await page.locator('.g-toggle').click();
    await expect(toggle).not.toBeChecked();
    await expect(accessWidget).toBeEmpty();
  });
});
