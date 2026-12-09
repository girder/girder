girderTest.startApp();

/**
 * The girderToken cookie is shared by every tab and window for a host, so
 * another Girder instance on the same host (or a login elsewhere in the
 * browser) can replace or clear the cookie that download links rely on.  The
 * app re-fetches the current user when the tab or window regains focus, and
 * the server re-sends the cookie if it differs from the header token.  The
 * cookie itself is HttpOnly, so only the client half is checked here; the
 * server half is covered by test/test_user_me_cookie.py.
 */
describe('Refresh the auth cookie on focus', function () {
    var userMeRequests = [];

    function countUserMe(event, xhr, settings) {
        if (settings.url.indexOf('/api/v1/user/me') !== -1) {
            userMeRequests.push(xhr);
        }
    }

    function dispatch(target, name) {
        var event = document.createEvent('Event');
        event.initEvent(name, false, false);
        target.dispatchEvent(event);
    }

    function waitForRefresh() {
        waitsFor(function () {
            return girder.app._focusRefreshRequest !== null;
        }, 'the focus refresh request to start');
        waitsFor(function () {
            return girder.app._focusRefreshRequest === null;
        }, 'the focus refresh request to finish');
    }

    it('register a user (first is admin)',
        girderTest.createUser('admin',
            'admin@girder.test',
            'Admin',
            'Admin',
            'adminpassword!'));

    it('start counting requests', function () {
        girderTest.waitForLoad();
        runs(function () {
            $(document).on('ajaxSend', countUserMe);
        });
    });

    it('refreshes the current user when the window regains focus', function () {
        runs(function () {
            userMeRequests = [];
            dispatch(window, 'focus');
        });
        waitForRefresh();
        runs(function () {
            expect(userMeRequests.length).toBe(1);
            expect(userMeRequests[0].status).toBe(200);
            expect(girder.auth.getCurrentUser().get('login')).toBe('admin');
        });
    });

    it('makes a single request when focus and visibilitychange fire together', function () {
        runs(function () {
            userMeRequests = [];
            dispatch(window, 'focus');
            dispatch(document, 'visibilitychange');
            dispatch(window, 'focus');
        });
        waitForRefresh();
        runs(function () {
            expect(userMeRequests.length).toBe(1);
        });
    });

    it('makes no request once the listeners are unbound', function () {
        runs(function () {
            userMeRequests = [];
            girder.app.unbindFocusRefresh();
            dispatch(window, 'focus');
        });
        waits(200);
        runs(function () {
            expect(girder.app._focusRefreshRequest).toBe(null);
            expect(userMeRequests.length).toBe(0);
            girder.app.bindFocusRefresh();
        });
    });

    it('logout', girderTest.logout());

    it('makes no request when logged out', function () {
        girderTest.waitForLoad();
        runs(function () {
            userMeRequests = [];
            dispatch(window, 'focus');
        });
        waits(200);
        runs(function () {
            expect(girder.app._focusRefreshRequest).toBe(null);
            expect(userMeRequests.length).toBe(0);
            $(document).off('ajaxSend', countUserMe);
        });
    });
});
