import { expect, Page, test } from '@playwright/test';

import { setupServer } from '../server';
import { createUser } from '../util';

/**
 * Make a REST request as the logged-in user through the client's own
 * rest module, so that the token and API root are handled for us.
 */
const api = async (page: Page, opts: Record<string, unknown>) => page.evaluate((opts) => {
  return new Promise((resolve, reject) => {
    // @ts-ignore - window.girder is available at runtime
    window.girder.rest.restRequest(opts).done((resp: unknown) => resolve(resp)).fail((resp: unknown) => reject(resp));
  });
}, opts);

/**
 * Plugins add entries to menus and buttons to the hierarchy widget by
 * finding core markup and inserting next to it. The htk style rewrites that
 * markup, so this checks that every plugin shipped with Girder still puts
 * its additions inside the htk menus and bars rather than beside them.
 */
test.describe('Test the UI style setting: plugin additions in the htk style', () => {
  setupServer();

  test('plugin entries land inside the htk menus and bars', async ({ page }) => {
    await createUser(page, 'admin');
    await api(page, { url: 'system/setting', method: 'PUT', data: { key: 'core.ui_style', value: 'htk' } });
    const me = await api(page, { url: 'user/me' }) as { _id: string };
    const folders = await api(page, {
      url: 'folder', data: { parentType: 'user', parentId: me._id },
    }) as { _id: string, name: string }[];
    const privateId = folders.find((folder) => folder.name === 'Private')!._id;
    // slicer_cli_web adds a button to its task folder
    await api(page, { url: 'system/setting', method: 'PUT', data: { key: 'slicer_cli_web.task_folder', value: privateId } });
    await page.reload();
    await expect(page.locator('html')).toHaveClass(/g-ui-htk/);

    // jobs adds an entry to the user menu
    await page.locator('#g-app-header-container .g-user-dropdown-link').click();
    await expect(page.locator('#g-user-action-menu a.g-my-jobs')).toBeVisible();
    await page.locator('#g-user-action-menu a.g-my-folders').click();
    await page.locator('a.g-folder-list-link', { hasText: 'Private' }).click();
    await expect(page.locator('.g-folder-actions-button:visible')).toHaveCount(1);

    // authorized_upload and local_checkout add entries to the folder actions
    // menu; local_checkout adds its entry once its settings have been fetched
    const menu = page.locator('.g-folder-actions-menu');
    await expect(menu.locator('> a.g-authorize-upload-here')).toHaveCount(1);
    await expect(menu.locator('> a.g-local-checkout')).toHaveCount(1);
    // The htk menu holds links directly; anything else is outside the layout
    await expect(menu.locator('> :not(a)')).toHaveCount(0);
    await expect(page.locator('.g-hierarchy-actions-header li')).toHaveCount(0);
    await expect(page.locator('.g-authorize-upload-here')).toBeHidden();
    await expect(page.locator('.g-local-checkout')).toBeHidden();
    await page.locator('.g-folder-actions-button:visible').click();
    await expect(menu.locator('> a.g-authorize-upload-here')).toBeVisible();
    await expect(menu.locator('> a.g-local-checkout')).toBeVisible();
    await page.keyboard.press('Escape');

    // slicer_cli_web adds its button next to the upload button
    const buttons = page.locator('.g-folder-header-buttons');
    await expect(buttons.locator('.g-upload-slicer-cli-task-button')).toBeVisible();
    await expect(buttons.locator('.g-upload-here-button')).toBeVisible();
  });
});
