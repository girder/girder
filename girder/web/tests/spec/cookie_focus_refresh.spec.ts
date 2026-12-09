import { expect, test } from '@playwright/test';

import { setupServer } from '../server';
import { createUser, logout, waitForIdlePage } from '../util';

/**
 * The girderToken cookie is shared by every tab and window for a host, while
 * the token in localStorage is per origin, so another Girder instance on the
 * same host (or a login elsewhere in the browser) can replace or clear the
 * cookie that download links rely on. The app re-fetches the current user when
 * the tab or window regains focus, and the server re-sends the cookie if it
 * differs from the header token.
 */
test.describe('Refresh the auth cookie on focus', () => {
    setupServer();

    const getCookie = async (page, context) => (
        (await context.cookies(page.url())).find((cookie) => cookie.name === 'girderToken')
    );

    const overwriteCookie = async (page, context, value: string) => {
        await context.addCookies([{
            name: 'girderToken',
            value,
            domain: new URL(page.url()).hostname,
            path: '/',
        }]);
        expect((await getCookie(page, context))?.value).toBe(value);
    };

    test('a replaced or cleared cookie is restored on focus', async ({ page, context }) => {
        await createUser(page);
        const token = await page.evaluate(() => window.localStorage.getItem('girderToken'));
        expect(token).toBeTruthy();
        expect((await getCookie(page, context))?.value).toBe(token);

        // Another instance on the same host replaced the cookie.
        await overwriteCookie(page, context, 'tokenfromanotherinstance');
        await page.evaluate(() => window.dispatchEvent(new Event('focus')));
        await expect.poll(async () => (await getCookie(page, context))?.value).toBe(token);

        // The cookie was cleared, for example by a logout on another instance.
        await context.clearCookies();
        expect(await getCookie(page, context)).toBeUndefined();
        await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
        await expect.poll(async () => (await getCookie(page, context))?.value).toBe(token);

        // When the cookie already matches, focus does not touch it. A tab
        // switch fires both events back to back; only one request is made.
        const requests: string[] = [];
        page.on('request', (request) => requests.push(request.url()));
        await page.evaluate(() => {
            window.dispatchEvent(new Event('focus'));
            document.dispatchEvent(new Event('visibilitychange'));
        });
        await expect.poll(() => requests.filter((url) => url.endsWith('/api/v1/user/me')).length).toBe(1);
        await waitForIdlePage(page);
        expect(requests.filter((url) => url.endsWith('/api/v1/user/me'))).toHaveLength(1);
        expect((await getCookie(page, context))?.value).toBe(token);

        // Once logged out, focus makes no request at all.
        await logout(page);
        await waitForIdlePage(page);
        requests.length = 0;
        await page.evaluate(() => window.dispatchEvent(new Event('focus')));
        await page.waitForTimeout(1500);
        expect(requests.filter((url) => url.endsWith('/api/v1/user/me'))).toHaveLength(0);
    });
});
