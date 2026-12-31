import fs from 'fs';
import { createRequire } from 'module';
import path from 'path';
import { fileURLToPath } from 'url';

import { expect, test } from '@playwright/test';
import pug from 'pug';

const nodeRequire = createRequire(import.meta.url);
const stylus = nodeRequire('stylus');

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const stylPath = path.join(__dirname, '../../src/stylesheets/widgets/hierarchyWidget.styl');
const templatePath = path.join(__dirname, '../../src/templates/widgets/hierarchyWidget.pug');

const compileStylus = (filename: string): Promise<string> => new Promise((resolve, reject) => {
    stylus(fs.readFileSync(filename, 'utf8'))
        .set('filename', filename)
        .render((err: Error | null, css: string) => {
            if (err) {
                reject(err);
            } else {
                resolve(css);
            }
        });
});

/**
 * Render the real hierarchy template in a page that mimics the fixed application
 * header and default layout, so the sticky geometry can be checked without a server.
 */
const renderHierarchyFixture = async (css: string): Promise<string> => {
    const template = pug.compileFile(templatePath, { compileDebug: false });
    const hierarchy = template({
        type: 'folder',
        model: {
            name: () => 'Sticky Header Folder',
            downloadUrl: () => '#'
        },
        level: 2,
        AccessType: { WRITE: 1, ADMIN: 2 },
        capitalize: (value: string) => value.charAt(0).toUpperCase() + value.slice(1),
        showActions: true,
        showMetadata: false,
        checkboxes: true,
        showDownload: false,
        onFolderSelect: false,
        itemFilter: undefined
    });

    return [
        '<!doctype html><html><head><style>',
        'body { margin: 0; }',
        '#g-app-header-container { position: fixed; top: 0; left: 0; right: 0; height: 52px; background: #333; z-index: 50; }',
        '#g-app-body-container.g-default-layout { padding: 62px 10px 10px; }',
        '.g-item-list-entry { height: 30px; }',
        'body.wide .g-hierarchy-widget { width: 1400px; }',
        css,
        '</style></head><body>',
        '<div id="g-app-header-container"></div>',
        '<div id="g-app-body-container" class="g-default-layout">',
        hierarchy,
        '</div></body></html>'
    ].join('\n');
};

const addItems = async (page: import('@playwright/test').Page, count: number) => {
    await page.evaluate((numItems) => {
        const list = document.createElement('ul');
        list.className = 'g-item-list';
        for (let i = 0; i < numItems; i += 1) {
            const entry = document.createElement('li');
            entry.className = 'g-item-list-entry';
            const checkbox = document.createElement('input');
            checkbox.className = 'g-list-checkbox';
            checkbox.type = 'checkbox';
            const link = document.createElement('a');
            link.className = 'g-item-list-link';
            link.textContent = `Item ${i}`;
            entry.appendChild(checkbox);
            entry.appendChild(link);
            list.appendChild(entry);
        }
        document.querySelector('.g-item-list-container')?.appendChild(list);
    }, count);
};

const headerGeometry = (page: import('@playwright/test').Page) => page.evaluate(() => {
    const header = document.querySelector('.g-hierarchy-actions-header') as HTMLElement;
    const appHeader = document.querySelector('#g-app-header-container') as HTMLElement;
    const widget = document.querySelector('.g-hierarchy-widget') as HTMLElement;
    const headerRect = header.getBoundingClientRect();
    const widgetRect = widget.getBoundingClientRect();
    return {
        position: getComputedStyle(header).position,
        top: headerRect.top,
        appHeaderBottom: appHeader.getBoundingClientRect().bottom,
        headerLeft: headerRect.left,
        headerWidth: headerRect.width,
        widgetLeft: widgetRect.left,
        widgetWidth: widgetRect.width
    };
});

test.describe('Hierarchy actions header sticky layout', () => {
    test('stays below the fixed application header while scrolling', async ({ page }) => {
        await page.setContent(await renderHierarchyFixture(await compileStylus(stylPath)));
        await addItems(page, 150);
        await page.evaluate(() => window.scrollTo(0, 700));

        const geometry = await headerGeometry(page);
        expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
        expect(geometry.position).toBe('sticky');
        expect(geometry.top).toBeCloseTo(geometry.appHeaderBottom, 1);
        expect(geometry.headerWidth).toBeCloseTo(geometry.widgetWidth - 2, 1);

        // The header's controls must remain usable while it is stuck.
        const selectAll = page.locator('.g-hierarchy-actions-header .g-select-all');
        await selectAll.check();
        await expect(selectAll).toBeChecked();

        const actionsButton = page.locator('.g-hierarchy-actions-header .g-folder-actions-button');
        await expect(actionsButton).toBeVisible();
        await page.evaluate(() => {
            (window as any).__actionsButtonClicks = 0;
            document.querySelector('.g-hierarchy-actions-header .g-folder-actions-button')
                ?.addEventListener('click', () => {
                    (window as any).__actionsButtonClicks += 1;
                });
        });
        await actionsButton.click();
        await expect.poll(() => page.evaluate(() => (window as any).__actionsButtonClicks)).toBe(1);
    });

    test('keeps its width and follows horizontal scrolling', async ({ page }) => {
        await page.setViewportSize({ width: 800, height: 720 });
        await page.setContent(await renderHierarchyFixture(await compileStylus(stylPath)));
        await page.evaluate(() => {
            document.body.classList.add('wide');
        });
        await addItems(page, 150);
        await page.evaluate(() => window.scrollTo(200, 700));

        const geometry = await headerGeometry(page);
        expect(await page.evaluate(() => window.scrollX)).toBeGreaterThan(0);
        expect(geometry.position).toBe('sticky');
        expect(geometry.top).toBeCloseTo(geometry.appHeaderBottom, 1);
        expect(geometry.headerWidth).toBeCloseTo(geometry.widgetWidth - 2, 1);
        expect(geometry.headerLeft).toBeCloseTo(geometry.widgetLeft + 1, 1);
    });
});
