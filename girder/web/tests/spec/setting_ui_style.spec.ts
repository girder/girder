import { expect, Page, test } from '@playwright/test';

import { setupServer } from '../server';
import { createUser, waitForDialog, waitForIdlePage } from '../util';

/**
 * Change a setting through the REST API as the logged-in user.
 */
const setSetting = async (page: Page, key: string, value: string) => {
  const girderToken = await page.evaluate(() => window.localStorage.getItem('girderToken'));
  const resp = await page.request.put(new URL('/api/v1/system/setting', page.url()).toString(), {
    headers: { 'Girder-Token': girderToken! },
    form: { key, value },
  });
  expect(resp.ok()).toBeTruthy();
};

const goToMyFolders = async (page: Page, login: string) => {
  await page.locator('#g-app-header-container').getByText(login).click();
  await page.locator('a.g-my-folders').click();
  await expect(page.locator('a.g-folder-list-link', { hasText: 'Private' })).toBeVisible();
};

/**
 * The theme colors the htk style derives from the default banner color
 * (#3F3B3B, which is hsl(0, 3%, 24%)).
 */
const themeColorVariables = async (page: Page) => page.evaluate(() => {
  const style = getComputedStyle(document.documentElement);
  return ['h', 's', 'l'].map((c) => style.getPropertyValue(`--primary-${c}`).trim());
});

test.describe('Test the UI style setting: classic', () => {
  setupServer();

  test('classic style is the default', async ({ page }) => {
    await createUser(page, 'admin');

    await expect(page.locator('html')).not.toHaveClass(/g-ui-htk/);
    await expect(page.locator('link[data-g-ui-style="htk"]')).toHaveCount(0);
    expect(await themeColorVariables(page)).toEqual(['', '', '']);

    // The classic header is drawn on the banner color and has no navigation links
    await expect(page.locator('.g-header-wrapper')).toHaveCSS('background-color', 'rgb(63, 59, 59)');
    await expect(page.locator('#g-app-header-container').getByRole('link', { name: 'Image Explorer' })).toHaveCount(0);
    await expect(page.locator('#g-app-header-container').getByRole('link', { name: 'Home' })).toHaveCount(0);

    // The classic hierarchy widget uses the bootstrap breadcrumb and has no
    // way up from the top level
    await goToMyFolders(page, 'admin');
    await expect(page.locator('.g-hierarchy-breadcrumb-bar ol.breadcrumb')).toBeVisible();
    await expect(page.locator('.g-hierarchy-level-up')).toHaveCount(0);
    await expect(page.locator('.g-folder-actions-menu>li>a.g-create-subfolder')).toHaveCount(1);
  });
});

test.describe('Test the UI style setting: htk', () => {
  setupServer();

  test('htk style', async ({ page }) => {
    await createUser(page, 'admin');
    await setSetting(page, 'core.ui_style', 'htk');
    await page.reload();

    await expect(page.locator('html')).toHaveClass(/g-ui-htk/);
    // The htk stylesheet is loaded after the core stylesheet, so that it
    // overrides bootstrap where they conflict, and before plugin stylesheets.
    await expect(page.locator('link[data-g-ui-style="htk"]')).toHaveCount(1);
    expect(await page.evaluate(() => {
      const sheets = Array.from(document.head.querySelectorAll('link[rel="stylesheet"]')) as HTMLLinkElement[];
      const htk = sheets.findIndex((link) => link.dataset.gUiStyle === 'htk');
      const core = sheets.findIndex((link) => link.href.includes('/assets/'));
      const plugin = sheets.findIndex((link) => link.hasAttribute('data-g-plugin-stylesheet'));
      return { htk, core, plugin };
    })).toMatchObject({ htk: expect.any(Number), core: expect.any(Number), plugin: expect.any(Number) });
    expect(await page.evaluate(() => {
      const sheets = Array.from(document.head.querySelectorAll('link[rel="stylesheet"]')) as HTMLLinkElement[];
      const htk = sheets.findIndex((link) => link.dataset.gUiStyle === 'htk');
      const core = sheets.findIndex((link) => link.href.includes('/assets/'));
      const plugin = sheets.findIndex((link) => link.hasAttribute('data-g-plugin-stylesheet'));
      return core >= 0 && plugin >= 0 && core < htk && htk < plugin;
    })).toBeTruthy();
    // Tailwind's base layer is in effect
    await expect(page.locator('body')).toHaveCSS('background-color', 'rgb(244, 244, 245)');
    expect(await themeColorVariables(page)).toEqual(['0', '3%', '24%']);

    // The htk header is white with navigation links, and highlights the current section
    const header = page.locator('#g-app-header-container');
    await expect(page.locator('.g-header-wrapper')).toHaveCSS('background-color', 'rgb(255, 255, 255)');
    const homeTab = header.getByRole('listitem').filter({ has: page.getByRole('link', { name: 'Home' }) });
    const explorerTab = header.getByRole('listitem').filter({ has: page.getByRole('link', { name: 'Image Explorer' }) });
    await expect(homeTab).toHaveClass(/border-primary/);
    await expect(explorerTab).not.toHaveClass(/border-primary/);
    await header.getByRole('link', { name: 'Image Explorer' }).click();
    await expect(page.locator('.g-collection-create-button')).toBeVisible();
    await expect(explorerTab).toHaveClass(/border-primary/);
    await expect(homeTab).not.toHaveClass(/border-primary/);

    // The htk hierarchy widget has its own breadcrumb bar with child counts
    // and a way up, and lays out the action menus differently
    await goToMyFolders(page, 'admin');
    await expect(page.locator('.g-hierarchy-breadcrumb-bar ol.breadcrumb')).toHaveCount(0);
    await expect(page.locator('.g-hierarchy-breadcrumb-bar .g-hierarchy-level-up')).toBeVisible();
    await expect(page.locator('.g-hierarchy-breadcrumb-bar .g-subfolder-count')).toHaveText('2');

    await page.locator('.g-folder-actions-button:visible').click();
    await page.locator('.g-folder-actions-menu a.g-create-subfolder:visible').click();
    await waitForDialog(page);
    await page.locator('#g-name').fill('htkFolder');
    await page.locator('#g-dialog-container .g-save-folder').click();
    const folderLink = page.locator('a.g-folder-list-link', { hasText: 'htkFolder' });
    await expect(folderLink).toBeVisible();
    await expect(page.locator('.g-hierarchy-breadcrumb-bar .g-subfolder-count')).toHaveText('3');

    // Descend into the folder, where the actions menu offers a download, and
    // come back up
    await folderLink.click();
    await expect(page.locator('.g-hierarchy-breadcrumb-bar a.g-breadcrumb-link', { hasText: 'first last' })).toBeVisible();
    await expect(page.locator('.g-hierarchy-breadcrumb-bar .g-item-count')).toHaveText('0');
    await page.locator('.g-folder-actions-button:visible').click();
    await expect(page.locator('.g-folder-actions-menu a.g-download-folder:visible')).toHaveCount(1);
    await page.keyboard.press('Escape');
    await page.locator('.g-hierarchy-level-up').click();
    await expect(folderLink).toBeVisible();
    await expect(page.locator('.g-hierarchy-breadcrumb-bar a.g-breadcrumb-link')).toHaveCount(0);

    // The checked actions menu
    await page.locator('.g-folder-list-entry', { hasText: 'htkFolder' }).locator('.g-list-checkbox').check();
    await page.locator('.g-checked-actions-button').click();
    await expect(page.locator('.g-checked-actions-menu a.g-download-checked:visible')).toHaveCount(1);
    await expect(page.locator('.g-checked-actions-menu a.g-pick-checked:visible')).toHaveCount(1);
    await page.keyboard.press('Escape');
    // Move off the checked actions button, whose hover tooltip overlaps the
    // "up one level" button
    await page.mouse.move(0, 0);

    // Going up from a user's top level goes to the list of users
    await page.locator('.g-hierarchy-level-up').click();
    await expect(page).toHaveURL(/#users$/);
    await expect(page.locator('.g-user-list-entry', { hasText: 'admin' })).toBeVisible();

    // The download visibility setting is honored by the htk menus
    await setSetting(page, 'core.show_download', 'none');
    await page.reload();
    await goToMyFolders(page, 'admin');
    await page.locator('.g-folder-list-entry', { hasText: 'htkFolder' }).locator('.g-list-checkbox').check();
    await page.locator('.g-checked-actions-button').click();
    await expect(page.locator('.g-checked-actions-menu a.g-pick-checked:visible')).toHaveCount(1);
    await expect(page.locator('.g-checked-actions-menu a.g-download-checked')).toHaveCount(0);
    await page.keyboard.press('Escape');
    await folderLink.click();
    await expect(page.locator('.g-hierarchy-breadcrumb-bar a.g-breadcrumb-link', { hasText: 'first last' })).toBeVisible();
    await page.locator('.g-folder-actions-button:visible').click();
    await expect(page.locator('.g-folder-actions-menu a.g-create-subfolder:visible')).toHaveCount(1);
    await expect(page.locator('.g-folder-actions-menu a.g-download-folder')).toHaveCount(0);
  });
});

test.describe('Test the UI style setting: header navigation label', () => {
  setupServer();

  test('header navigation label setting', async ({ page }) => {
    await createUser(page, 'admin');
    await setSetting(page, 'core.ui_style', 'htk');
    await setSetting(page, 'core.ui_header_nav_label', 'Browse');
    await page.reload();

    const header = page.locator('#g-app-header-container');
    await expect(header.getByRole('link', { name: 'Browse' })).toBeVisible();
    await expect(header.getByRole('link', { name: 'Image Explorer' })).toHaveCount(0);
    await header.getByRole('link', { name: 'Browse' }).click();
    await expect(page.locator('.g-collection-create-button')).toBeVisible();

    // The classic header has no such link, whatever the label
    await setSetting(page, 'core.ui_style', 'classic');
    await page.reload();
    await expect(page.locator('html')).not.toHaveClass(/g-ui-htk/);
    await expect(header.getByRole('link', { name: 'Browse' })).toHaveCount(0);
  });
});

test.describe('Test the UI style setting: system configuration page', () => {
  setupServer();

  test('settings are shown on the system configuration page', async ({ page }) => {
    await createUser(page, 'admin');
    await setSetting(page, 'core.ui_style', 'htk');
    await setSetting(page, 'core.ui_header_nav_label', 'Browse');
    await page.reload();

    await page.getByRole('link', { name: 'Admin console' }).click();
    await page.locator('.g-server-config').click();
    await expect(page.getByText('System configuration')).toBeVisible();
    await expect(page.locator('#g-core-ui-style')).toHaveValue('htk');
    await expect(page.locator('#g-core-ui-style')).toHaveAttribute('disabled');
    await expect(page.locator('#g-core-ui-header-nav-label')).toHaveValue('Browse');
    await expect(page.locator('#g-core-ui-header-nav-label')).toHaveAttribute('disabled');
  });
});

test.describe('Test the UI style setting: search field', () => {
  setupServer();

  test('the search mode menu and "Search here" work in the htk style', async ({ page }) => {
    await createUser(page, 'admin');
    await setSetting(page, 'core.ui_style', 'htk');

    // Put a folder of the same name under Public and under Private, so that
    // "Search here" can be seen to narrow the results
    const girderToken = await page.evaluate(() => window.localStorage.getItem('girderToken'));
    const headers = { 'Girder-Token': girderToken! };
    const apiRoot = new URL('/api/v1/', page.url()).toString();
    const me = await (await page.request.get(`${apiRoot}user/me`, { headers })).json();
    const folders = await (await page.request.get(`${apiRoot}folder`, {
      headers, params: { parentType: 'user', parentId: me._id },
    })).json();
    for (const folder of folders) {
      const resp = await page.request.post(`${apiRoot}folder`, {
        headers, form: { parentType: 'folder', parentId: folder._id, name: 'needle' },
      });
      expect(resp.ok()).toBeTruthy();
    }

    await page.reload();
    await expect(page.locator('html')).toHaveClass(/g-ui-htk/);
    await goToMyFolders(page, 'admin');
    await page.locator('a.g-folder-list-link', { hasText: 'Private' }).click();
    await expect(page.locator('a.g-folder-list-link', { hasText: 'needle' })).toBeVisible();

    const search = page.locator('#g-app-header-container .g-search-wrapper');
    const popover = page.locator('.popover');
    const results = search.locator('.g-search-results .g-search-result-element');

    // The mode menu opens on click and offers the modes and "Search here"
    await search.locator('.g-search-mode-choose').click();
    await expect(popover).toBeVisible();
    await expect(popover.locator('.g-search-mode-radio')).toHaveCount(2);
    await expect(popover.locator('.g-search-local-checkbox')).not.toBeChecked();

    // Choosing a mode closes the menu
    await popover.locator('.g-search-mode-radio[value="prefix"]').click();
    await expect(popover).toBeHidden();
    await search.locator('.g-search-field').fill('needle');
    await expect(results).toHaveCount(2);

    // "Search here" restricts the results to the current folder
    await search.locator('.g-search-mode-choose').click();
    await expect(popover).toBeVisible();
    await expect(popover.locator('.g-search-mode-radio[value="prefix"]')).toBeChecked();
    await popover.locator('.g-search-local-checkbox').check();
    await expect(popover).toBeHidden();
    await expect(results).toHaveCount(1);

    // Clicking away closes the menu without changing anything
    await search.locator('.g-search-mode-choose').click();
    await expect(popover).toBeVisible();
    await expect(popover.locator('.g-search-local-checkbox')).toBeChecked();
    await page.locator('.g-hierarchy-breadcrumb-bar').click({ position: { x: 5, y: 5 } });
    await expect(popover).toBeHidden();
    await search.locator('.g-search-field').fill('needl');
    await expect(results).toHaveCount(1);

    // The menu can be opened and closed from the keyboard
    await search.locator('.g-search-mode-choose').focus();
    await page.keyboard.press('Enter');
    await expect(popover).toBeVisible();
    await page.keyboard.press('Enter');
    await expect(popover).toBeHidden();
    await page.keyboard.press('Space');
    await expect(popover).toBeVisible();
    await page.keyboard.press('Space');
    await expect(popover).toBeHidden();

    // The result page carries the restriction
    await search.locator('.g-search-field').press('Enter');
    await expect(page).toHaveURL(/#search\/results\?query=needl&mode=prefix&parentType=folder&parentId=[0-9a-f]{24}$/);
  });
});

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
 * The id of one of the current user's top level folders.
 */
const userFolderId = async (page: Page, name: string) => {
  const me = await api(page, { url: 'user/me' }) as { _id: string };
  const folders = await api(page, {
    url: 'folder', data: { parentType: 'user', parentId: me._id },
  }) as { _id: string, name: string }[];
  return folders.find((folder) => folder.name === name)!._id;
};

test.describe('Test the UI style setting: collection page', () => {
  setupServer();

  test('collection actions are in the hierarchy widget in the htk style', async ({ page }) => {
    await createUser(page, 'admin');
    await setSetting(page, 'core.ui_style', 'htk');
    await api(page, { url: 'collection', method: 'POST', data: { name: 'htkColl' } });
    await page.reload();
    await expect(page.locator('html')).toHaveClass(/g-ui-htk/);

    await page.locator('#g-app-header-container').getByRole('link', { name: 'Image Explorer' }).click();
    await page.locator('.g-collection-link', { hasText: 'htkColl' }).click();
    const breadcrumb = page.locator('.g-hierarchy-breadcrumb-bar');
    await expect(breadcrumb).toContainText('htkColl');

    // The classic collection header and its actions menu are not drawn; the
    // actions are offered by the hierarchy widget instead
    await expect(page.locator('.g-collection-header')).toHaveCount(0);
    await expect(page.locator('.g-collection-actions-button')).toHaveCount(0);
    await expect(page.locator('.g-collection-name')).toHaveCount(0);

    // Access control
    await page.locator('.g-folder-header-buttons .g-edit-access:visible').click();
    await waitForDialog(page);
    await expect(page.locator('#g-dialog-container .modal-title')).toHaveText('Access control');
    await page.locator('#g-dialog-container button.close').click();
    await expect(page.locator('#g-dialog-container')).toBeHidden();

    // The actions menu offers the collection actions
    const menu = page.locator('.g-folder-actions-menu');
    await page.locator('.g-folder-actions-button:visible').click();
    await expect(menu.locator('a.g-download-folder:visible')).toHaveText(/Download collection/);
    await expect(menu.locator('a.g-create-subfolder:visible')).toHaveCount(1);
    await expect(menu.locator('a.g-create-item')).toHaveCount(0);
    await expect(menu.locator('a.g-edit-folder:visible')).toHaveText(/Edit collection/);
    await expect(menu.locator('a.g-delete-folder:visible')).toHaveText(/Delete this collection/);

    // Edit the collection
    await menu.locator('a.g-edit-folder:visible').click();
    await waitForDialog(page);
    await expect(page.locator('#g-name')).toHaveValue('htkColl');
    await page.locator('#g-name').fill('htkCollRenamed');
    await page.locator('#g-dialog-container .g-save-collection').click();
    await expect(page.locator('#g-dialog-container')).toBeHidden();
    await expect(breadcrumb).toContainText('htkCollRenamed');

    // Create a folder in it
    await page.locator('.g-folder-actions-button:visible').click();
    await menu.locator('a.g-create-subfolder:visible').click();
    await waitForDialog(page);
    await page.locator('#g-name').fill('collFolder');
    await page.locator('#g-dialog-container .g-save-folder').click();
    const folderLink = page.locator('a.g-folder-list-link', { hasText: 'collFolder' });
    await expect(folderLink).toBeVisible();
    await expect(breadcrumb.locator('.g-subfolder-count')).toHaveText('1');

    // Going up from a collection goes to the list of collections
    await page.locator('.g-hierarchy-level-up').click();
    await expect(page).toHaveURL(/#collections$/);
    await page.locator('.g-collection-link', { hasText: 'htkCollRenamed' }).click();
    await expect(folderLink).toBeVisible();

    // Inside the folder, the menu offers the folder actions
    await folderLink.click();
    await expect(breadcrumb.locator('a.g-breadcrumb-link', { hasText: 'htkCollRenamed' })).toBeVisible();
    await page.locator('.g-folder-actions-button:visible').click();
    await expect(menu.locator('a.g-create-item:visible')).toHaveCount(1);
    await expect(menu.locator('a.g-edit-folder:visible')).toHaveText(/Edit folder/);
    await expect(menu.locator('a.g-delete-folder:visible')).toHaveText(/Delete this folder/);
    await page.keyboard.press('Escape');

    // Back in the collection, delete the folder through the checked actions
    await breadcrumb.locator('a.g-breadcrumb-link', { hasText: 'htkCollRenamed' }).click();
    await expect(folderLink).toBeVisible();
    await page.locator('.g-select-all').check();
    await page.locator('.g-checked-actions-button').click();
    await page.locator('.g-checked-actions-menu a.g-delete-checked:visible').click();
    await expect(page.locator('#g-confirm-button:visible')).toBeVisible();
    await page.locator('#g-confirm-button').click();
    await expect(folderLink).toHaveCount(0);
    await expect(breadcrumb.locator('.g-subfolder-count')).toHaveText('0');

    // Deleting the collection asks for confirmation. Deleting it needs a
    // worker, which the test server does not have, so stop there.
    await page.locator('.g-folder-actions-button:visible').click();
    await menu.locator('a.g-delete-folder:visible').click();
    await expect(page.locator('#g-confirm-button:visible')).toBeVisible();
    await expect(page.locator('#g-dialog-container .modal-body')).toContainText('delete the collection htkCollRenamed');
    await page.locator('#g-dialog-container .modal-footer .btn-default').click();
    await expect(page.locator('#g-dialog-container')).toBeHidden();
    await expect(breadcrumb).toContainText('htkCollRenamed');
  });
});

test.describe('Test the UI style setting: checked actions', () => {
  setupServer();

  test('the checked actions menu moves, copies and deletes in the htk style', async ({ page }) => {
    await createUser(page, 'admin');
    await setSetting(page, 'core.ui_style', 'htk');
    const privateId = await userFolderId(page, 'Private');
    await api(page, { url: 'folder', method: 'POST', data: { parentType: 'folder', parentId: privateId, name: 'subA' } });
    await api(page, { url: 'folder', method: 'POST', data: { parentType: 'folder', parentId: privateId, name: 'subB' } });
    await api(page, { url: 'item', method: 'POST', data: { folderId: privateId, name: 'anItem' } });
    await page.reload();
    await expect(page.locator('html')).toHaveClass(/g-ui-htk/);

    await goToMyFolders(page, 'admin');
    await page.locator('a.g-folder-list-link', { hasText: 'Private' }).click();
    const checkboxes = page.locator('.g-list-checkbox');
    const itemCheckboxes = page.locator('.g-item-list-container .g-list-checkbox');
    const button = page.locator('.g-checked-actions-button');
    const menu = page.locator('.g-checked-actions-menu');
    await expect(checkboxes).toHaveCount(3);
    await expect(button).toBeDisabled();

    // Checking the item enables the menu, which shows what is checked
    await itemCheckboxes.first().check();
    await expect(button).toBeEnabled();
    await button.click();
    await expect(menu.locator('.g-checked-item-count')).toHaveText('1');
    await expect(menu.locator('.g-checked-folder-count')).toHaveCount(0);
    await expect(menu.locator('a.g-delete-checked:visible')).toHaveCount(1);

    // Pick the item and move it into subA
    await menu.locator('a.g-pick-checked:visible').click();
    await expect(menu).toBeHidden();
    await page.locator('a.g-folder-list-link', { hasText: 'subA' }).click();
    await expect(page.locator('.g-empty-parent-message:visible')).toBeVisible();
    await expect(button).toBeEnabled();
    await button.click();
    await expect(menu.locator('.g-checked-picked-count')).toHaveText('1');
    await expect(menu.locator('a.g-move-picked:visible')).toHaveCount(1);
    await expect(menu.locator('a.g-copy-picked:visible')).toHaveCount(1);
    await menu.locator('a.g-move-picked:visible').click();
    await expect(itemCheckboxes).toHaveCount(1);
    await expect(page.locator('.g-hierarchy-breadcrumb-bar .g-item-count')).toHaveText('1');

    // Back in Private, copy both folders into it
    await page.locator('a.g-breadcrumb-link', { hasText: 'Private' }).click();
    await expect(checkboxes).toHaveCount(2);
    await page.locator('.g-select-all').check();
    await button.click();
    await expect(menu.locator('.g-checked-folder-count')).toHaveText('2');
    await menu.locator('a.g-pick-checked:visible').click();
    await expect(menu).toBeHidden();
    await button.click();
    await menu.locator('a.g-copy-picked:visible').click();
    await expect(checkboxes).toHaveCount(4);
    await expect(page.locator('.g-hierarchy-breadcrumb-bar .g-subfolder-count')).toHaveText('4');

    // Picked resources can be cleared
    await page.locator('.g-select-all').check();
    await button.click();
    await menu.locator('a.g-pick-checked:visible').click();
    await expect(menu).toBeHidden();
    await button.click();
    await expect(menu.locator('a.g-clear-picked:visible')).toHaveCount(1);
    await menu.locator('a.g-clear-picked:visible').click();
    await expect(menu).toBeHidden();
    await button.click();
    await expect(menu.locator('a.g-clear-picked')).toHaveCount(0);
    await expect(menu.locator('a.g-move-picked')).toHaveCount(0);
    await page.keyboard.press('Escape');

    // Delete everything that is checked
    await page.locator('.g-select-all').check();
    await button.click();
    await menu.locator('a.g-delete-checked:visible').click();
    await expect(page.locator('#g-confirm-button:visible')).toBeVisible();
    await page.locator('#g-confirm-button').click();
    await expect(page.locator('.g-empty-parent-message:visible')).toBeVisible();
    await expect(checkboxes).toHaveCount(0);
    await expect(page.locator('.g-hierarchy-breadcrumb-bar .g-subfolder-count')).toHaveText('0');
  });
});

test.describe('Test the UI style setting: paginated hierarchy', () => {
  setupServer();

  test('the page bar of a paginated hierarchy is shown and hidden in the htk style', async ({ page }) => {
    await createUser(page, 'admin');
    await setSetting(page, 'core.ui_style', 'htk');
    const privateId = await userFolderId(page, 'Private');
    const paged = await api(page, {
      url: 'folder', method: 'POST', data: { parentType: 'folder', parentId: privateId, name: 'paged' },
    }) as { _id: string };
    const few = await api(page, {
      url: 'folder', method: 'POST', data: { parentType: 'folder', parentId: paged._id, name: 'few' },
    }) as { _id: string };
    for (let i = 0; i < 25; i += 1) {
      await api(page, { url: 'item', method: 'POST', data: { folderId: paged._id, name: `item ${i}` } });
    }
    await api(page, { url: 'item', method: 'POST', data: { folderId: few._id, name: 'only item' } });
    await page.reload();
    await expect(page.locator('html')).toHaveClass(/g-ui-htk/);

    // Pagination is used by the browser widget, so open one on the folder
    // once the app has settled, as rendering the layout empties the dialog
    // container
    await waitForIdlePage(page);
    await page.evaluate(async (folderId) => {
      // @ts-ignore - window.girder is available at runtime
      const girder = window.girder;
      // Shorten the pages so that a few items make several
      girder.collections.ItemCollection.prototype.pageLimit = 10;
      const folder = new girder.models.FolderModel({ _id: folderId });
      await new Promise((resolve, reject) => {
        folder.once('g:fetched', resolve).once('g:error', reject).fetch();
      });
      new girder.views.widgets.BrowserWidget({
        parentView: { registerChildView: () => undefined },
        el: girder.$('#g-dialog-container'),
        root: folder,
        showItems: true,
        selectItem: true,
        paginated: true,
        titleText: 'Paginated',
      }).render();
    }, paged._id);
    await waitForDialog(page);

    const bar = page.locator('#g-dialog-container .g-hierarachy-paginated-bar');
    const items = page.locator('#g-dialog-container .g-item-list-entry');
    await expect(items).toHaveCount(10);
    await expect(bar).toBeVisible();
    await expect(bar).not.toHaveClass(/htk-hidden/);
    await expect(bar.locator('#g-page-selection-input')).toHaveValue('1');
    await expect(bar).toContainText('of 3');

    // The last page holds the rest
    await bar.locator('li.g-page-next a').click();
    await expect(bar.locator('#g-page-selection-input')).toHaveValue('2');
    await expect(items).toHaveCount(10);
    await bar.locator('li.g-page-next a').click();
    await expect(bar.locator('#g-page-selection-input')).toHaveValue('3');
    await expect(items).toHaveCount(5);
    await expect(bar.locator('li.g-page-next')).toHaveClass(/disabled/);

    // A folder with one page of items has no page bar
    await page.locator('#g-dialog-container a.g-folder-list-link', { hasText: 'few' }).click();
    await expect(items).toHaveCount(1);
    await expect(bar).toBeHidden();
    await expect(bar).toHaveClass(/htk-hidden/);

    // And it comes back when returning to the paged folder
    await page.locator('#g-dialog-container .g-hierarchy-level-up').click();
    await expect(items).toHaveCount(10);
    await expect(bar).toBeVisible();
  });
});
