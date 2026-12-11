import logging
import wsgiref.util
from unittest import mock

import cherrypy
import pytest

from girder import events
from girder.api import access_log
from girder.api.access_log import AccessLogMiddleware, redactParams, redactQueryString, redactUrl
from girder.constants import TokenScope
from girder.models.api_key import ApiKey
from girder.models.token import Token


@pytest.mark.parametrize('path,query,expected', [
    ('/api/v1/file/1/download', 'token=abc', 'token=***'),
    ('/api/v1/api_key/token', 'key=abc&duration=1', 'key=***&duration=1'),
    ('/api/v1/system/setting', 'key=core.smtp_host', 'key=core.smtp_host'),
    ('/api/v1/system/setting', 'key=core.smtp.password&value=p',
     'key=core.smtp.password&value=***'),
    ('/api/v1/system/setting', 'list=%5B%7B%22key%22%3A%22a%22%7D%5D', 'list=***'),
    ('/api/v1/system/setting', 'value=p', 'value=***'),
    ('/api/v1/user/password', 'old=a&new=b', 'old=***&new=***'),
    ('/api/v1/oauth/google/callback', 'state=s&code=c', 'state=***&code=***'),
    ('/api/v1/item', 'code=c&state=s', 'code=c&state=s'),
    ('/x', 'Password=p&girderToken=t', 'Password=***&girderToken=***'),
    ('/x', '%74oken=abc', '%74oken=***'),
    ('/x', 'folderId=1&keyword=k&token=', 'folderId=1&keyword=k&token=***'),
    ('/x', 'flag&token=abc', 'flag&token=***'),
    ('/login', 'redirect=https://h/cb?token=abc&x=1', 'redirect=***&x=1'),
    ('/login', 'redirect=https%3A%2F%2Fh%2Fcb%3Fa%3D1%26token%3Dabc', 'redirect=***'),
    ('/login', 'redirect=https://h/cb?a=1', 'redirect=https://h/cb?a=1'),
])
def testRedactQueryString(path, query, expected):
    assert redactQueryString(query, path) == expected


def testRedactPluginNamesCaseInsensitively():
    with mock.patch.object(access_log, 'SENSITIVE_PARAMS', {'apiKey'}), \
            mock.patch.object(access_log, 'ROUTE_SENSITIVE_PARAMS', {r'/review/session': {'Key'}}):
        assert redactQueryString('APIKEY=a&next=https://h/?apikey=b', '/x') == \
            'APIKEY=***&next=***'
        assert redactParams({'key': 'k'}, '/api/v1/review/session') == {'key': '***'}


def testRedactQueryStringDeepNesting():
    # Only one level of nesting is inspected, so this must not recurse.
    query = 'x=' + '?a=' * 10000
    assert redactQueryString(query, '/x') == query


def testRedactUrl():
    assert redactUrl('https://x/?Password=p#frag') == 'https://x/?Password=***#frag'
    assert redactUrl('https://x/api/v1/api_key/token?key=k') == \
        'https://x/api/v1/api_key/token?key=***'
    assert redactUrl('') == ''


def testRedactParams():
    assert redactParams({
        'Token': 't', 'key': 'k', 'name': 'n', 'next': 'https://h/?token=t',
        'ids': ['a'], 'urls': ['b', 'https://h/?token=t'],
    }, '/item') == {
        'Token': '***', 'key': 'k', 'name': 'n', 'next': '***',
        'ids': ['a'], 'urls': '***',
    }
    assert redactParams({'key': 'k'}, '/api_key/token') == {'key': '***'}


@pytest.fixture
def accessLog(server, caplog):
    """
    Yield a function that makes a request through the access log middleware
    and returns the line it logged.
    """
    app = AccessLogMiddleware(cherrypy.tree)

    def request(path, query='', headers=None):
        environ = {'PATH_INFO': path, 'QUERY_STRING': query, 'REMOTE_ADDR': '127.0.0.1'}
        environ.update(headers or {})
        wsgiref.util.setup_testing_defaults(environ)
        status = []
        with caplog.at_level(logging.INFO, logger='girder.access'):
            caplog.clear()
            result = app(environ, lambda s, h, e=None: status.append(s))
            b''.join(result)
            result.close()
        lines = [r.getMessage() for r in caplog.records if r.name == 'girder.access']
        assert len(lines) == 1
        return status[0], lines[0]

    return request


def testAccessLogRedactsQueryString(accessLog, user):
    key = ApiKey().createApiKey(user, name='test')
    status, line = accessLog('/api/v1/api_key/token', f'key={key["key"]}',
                             {'REQUEST_METHOD': 'POST', 'CONTENT_LENGTH': '0'})
    assert status.startswith('200')
    assert key['key'] not in line
    assert '"POST /api/v1/api_key/token?key=*** HTTP/1.0" 200 ' in line


def testAccessLogRedactsReferer(accessLog):
    _, line = accessLog('/api/v1/system/version', headers={
        'HTTP_REFERER': 'https://h/?token=secret', 'HTTP_USER_AGENT': 'ua'})
    assert 'secret' not in line
    assert line.endswith('"https://h/?token=***" "ua"')


def testAccessLogRecordsUserId(accessLog, user):
    token = Token().createToken(user)
    _, line = accessLog('/api/v1/user/me', headers={'HTTP_GIRDER_TOKEN': str(token['_id'])})
    assert f' - {user["_id"]} [' in line
    assert str(token['_id']) not in line


def testAccessLogAnonymous(accessLog):
    _, line = accessLog('/api/v1/system/version')
    assert line.startswith('127.0.0.1 - - [')


def testAccessLogUsesForwardedAddress(accessLog):
    _, line = accessLog('/api/v1/system/version',
                        headers={'HTTP_X_FORWARDED_FOR': '203.0.113.9, 10.0.0.1'})
    assert line.startswith('203.0.113.9 - - [')


def testAccessLogRecordsUserOfScopedToken(accessLog, user):
    token = Token().createToken(user, scope=TokenScope.DATA_READ)
    _, line = accessLog('/api/v1/user/me', headers={'HTTP_GIRDER_TOKEN': str(token['_id'])})
    assert f' - {user["_id"]} [' in line


def testAccessLogIgnoresExpiredToken(accessLog, user):
    token = Token().createToken(user, days=-1)
    _, line = accessLog('/api/v1/user/me', headers={'HTTP_GIRDER_TOKEN': str(token['_id'])})
    assert ' - - [' in line


def testAccessLogRecordsUserFromAuthEvent(accessLog, admin):
    def handler(event):
        event.preventDefault()
        event.addResponse(admin)

    with events.bound('auth.user.get', 'test', handler):
        _, line = accessLog('/api/v1/user/me')
    assert f' - {admin["_id"]} [' in line


def testAccessLogDoesNotRunAuthHandlers(accessLog, user):
    # A public endpoint that never asks for the user is not attributed.
    token = Token().createToken(user)
    calls = []
    with events.bound('auth.user.get', 'test', calls.append):
        _, line = accessLog('/api/v1/system/version',
                            headers={'HTTP_GIRDER_TOKEN': str(token['_id'])})
    assert calls == []
    assert ' - - [' in line


def testAccessLogSilencesCherryPy(accessLog):
    # caplog also captures from loggers that do not propagate, so check what
    # reaches the root logger with a handler of our own.
    records = []
    handler = logging.Handler()
    handler.emit = records.append
    logging.getLogger().addHandler(handler)
    try:
        accessLog('/api/v1/system/version')
    finally:
        logging.getLogger().removeHandler(handler)
    assert not [r for r in records if r.name.startswith('cherrypy.access')]


@pytest.mark.parametrize('msg,args,expected', [
    ('%s - "WebSocket %s" [accepted]', ('10.0.0.1:1', '/notifications/me?token=abc'),
     '10.0.0.1:1 - "WebSocket /notifications/me?token=***" [accepted]'),
    ('%s - "WebSocket %s" %d', ('10.0.0.1:1', '/notifications/me?token=abc', 500),
     '10.0.0.1:1 - "WebSocket /notifications/me?token=***" 500'),
    ('%s - "WebSocket %s" 403', ('10.0.0.1:1', '/notifications/me'),
     '10.0.0.1:1 - "WebSocket /notifications/me" 403'),
    ('Started server process [%d]', (1,), 'Started server process [1]'),
])
def testWebSocketLogFilter(msg, args, expected):
    record = logging.LogRecord('uvicorn.error', logging.INFO, __file__, 1, msg, args, None)
    assert access_log.WebSocketLogFilter().filter(record)
    assert record.getMessage() == expected


@pytest.mark.asyncio
async def testWebSocketHandshakeLogMasksToken(asgiBoundServer, caplog):
    import websockets

    url = f'ws://127.0.0.1:{asgiBoundServer.boundPort}/notifications/me?token=s3cretToken'
    with caplog.at_level(logging.INFO, logger='uvicorn.error'):
        # The token is invalid, so the handshake is rejected and logged.
        with pytest.raises(websockets.exceptions.InvalidStatus):
            async with websockets.connect(url):
                pass
    lines = [r.getMessage() for r in caplog.records if 'WebSocket' in r.getMessage()]
    assert len(lines) == 1
    assert lines[0].endswith(' - "WebSocket /notifications/me?token=***" 403')
    assert 's3cretToken' not in caplog.text
