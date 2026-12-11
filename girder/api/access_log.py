"""
Girder's HTTP access log. Every request is logged once, by a WSGI middleware
wrapped around the whole CherryPy tree, in the combined log format with
secrets in query strings masked and the authenticated user id in the "remote
user" field. CherryPy's own access log is silenced in favor of this one.
"""
import datetime
import logging
import re
import urllib.parse

import cherrypy

logger = logging.getLogger('girder.access')

# Parameters that hold secrets on any route. Names are compared
# case-insensitively. Plugins may add to this set.
SENSITIVE_PARAMS = {
    'access_token',
    'client_secret',
    'girdertoken',
    'password',
    'refresh_token',
    'secret',
    'token',
}
# Parameters that hold secrets only on some routes, keyed by a regex matched
# against the end of the request path. Plugins may add to this dict.
ROUTE_SENSITIVE_PARAMS = {
    r'/api_key/token': {'key'},
    r'/user/password': {'old', 'new'},
    r'/oauth/[^/]+/callback': {'code', 'state'},
    # in the query string even for PUT.
    r'/system/setting': {'value', 'list'},
}
REDACTED = '***'

# The key in the WSGI environ of a dict that collects what the access log needs
# from inside the request. CherryPy copies the environ, but not this dict.
ENVIRON_KEY = 'girder.accessLog'


def _lower(names):
    return {name.lower() for name in names}


def _sensitiveNames(path):
    names = _lower(SENSITIVE_PARAMS)
    for pattern, routeNames in ROUTE_SENSITIVE_PARAMS.items():
        if re.search(f'{pattern}/?$', path or ''):
            names |= _lower(routeNames)
    return names


def _embedsSecret(value):
    """
    Whether a parameter value is a URL whose query string holds a sensitive
    parameter, e.g. a redirect such as ``https://host/cb?token=abc``. Only one
    level of nesting is inspected.
    """
    if not isinstance(value, str) or '=' not in value:
        return False
    try:
        query = urllib.parse.urlsplit(value).query or value
    except ValueError:
        query = value
    sensitiveNames = _lower(SENSITIVE_PARAMS)
    return any(name.lower() in sensitiveNames
               for name, _ in urllib.parse.parse_qsl(query, keep_blank_values=True))


def _isSecret(name, value, sensitiveNames):
    values = value if isinstance(value, (list, tuple)) else [value]
    return name.lower() in sensitiveNames or any(_embedsSecret(v) for v in values)


def redactParams(params, path=None):
    """
    Mask the values of sensitive request parameters.

    :param params: a dict of request parameters; values may be lists.
    :param path: the request path, which selects route-specific parameters.
    :returns: a copy of the dict with sensitive values replaced.
    """
    sensitiveNames = _sensitiveNames(path)
    return {
        name: REDACTED if _isSecret(name, value, sensitiveNames) else value
        for name, value in params.items()
    }


def redactQueryString(query, path=None):
    """
    Mask the values of sensitive parameters in a raw query string.

    :param query: the query string, without the leading ``?``.
    :param path: the request path, which selects route-specific parameters.
    :returns: the query string with sensitive values replaced.
    """
    sensitiveNames = _sensitiveNames(path)
    parts = []
    for part in query.split('&'):
        rawName, sep, rawValue = part.partition('=')
        name = urllib.parse.unquote_plus(rawName)
        value = urllib.parse.unquote_plus(rawValue)
        if sep and _isSecret(name, value, sensitiveNames):
            rawValue = REDACTED
        parts.append(f'{rawName}{sep}{rawValue}')
    return '&'.join(parts)


def redactUrl(url):
    """
    Mask the values of sensitive parameters in the query string of a URL.
    """
    parts = urllib.parse.urlsplit(url)
    if not parts.query:
        return url
    return parts._replace(query=redactQueryString(parts.query, parts.path)).geturl()


class WebSocketLogFilter(logging.Filter):
    """
    Mask secrets in the lines uvicorn logs for WebSocket handshakes, such as
    ``'%s - "WebSocket %s" [accepted]'``, whose second argument is the request
    path with its query string. Uvicorn writes these to ``uvicorn.error``
    rather than its access log, so turning the access log off does not hide
    them, and the notification socket takes the user's token in the query.
    """

    def filter(self, record):
        args = record.args
        if '"WebSocket %s"' in str(record.msg) and isinstance(args, tuple) and len(args) >= 2:
            record.args = (args[0], redactUrl(str(args[1]))) + args[2:]
        return True


def setRequestUser(user):
    """
    Record the user of the current request for the access log. A later call
    replaces an earlier one, so the last user set is the one logged. When no
    user is set, the owner of the request's token is logged instead.

    :param user: the user document, or None.
    """
    _setRecordField('userId', user.get('_id') if user else None)


def setRequestToken(token):
    """
    Record the owner of the current request's token for the access log, even
    if the token lacks the scope the endpoint needs.

    :param token: the token document, or None.
    """
    userId = None
    if token and token['expires'] >= datetime.datetime.now(datetime.timezone.utc):
        userId = token.get('userId')
    _setRecordField('tokenUserId', userId)


def _setRecordField(field, value):
    record = (getattr(cherrypy.request, 'wsgi_environ', None) or {}).get(ENVIRON_KEY)
    if record is not None:
        record[field] = None if value is None else str(value)


def _recordRequest():
    """
    Record the client address of the current request for the access log.
    This runs as an ``on_end_request`` hook, while ``cherrypy.request`` is
    still the request, so it sees ``request.remote.ip`` as rewritten from
    ``X-Forwarded-For`` by the proxy tool; the access log and the audit log
    therefore name the same client.
    """
    _setRecordField('remoteAddr', cherrypy.request.remote.ip or None)


# Registered as cherrypy.tools.girderAccessLog by create_app.
recordRequestTool = cherrypy.Tool('on_end_request', _recordRequest)


def _quote(value):
    return '"%s"' % str(value).replace('\\', '\\\\').replace('"', '\\"')


def formatAccessLine(environ, status, size, now=None):
    """
    Format a combined log format line for a request.

    :param environ: the WSGI environ of the request.
    :param status: the response status line, e.g. ``'200 OK'``.
    :param size: the number of bytes in the response body.
    """
    now = now or datetime.datetime.now().astimezone()
    path = environ.get('SCRIPT_NAME', '') + environ.get('PATH_INFO', '')
    query = environ.get('QUERY_STRING', '')
    record = environ.get(ENVIRON_KEY, {})
    target = path + ('?' + redactQueryString(query, path) if query else '')
    requestLine = '%s %s %s' % (
        environ.get('REQUEST_METHOD', '-'), target, environ.get('SERVER_PROTOCOL', '-'))
    return '%s - %s [%s] %s %s %s %s %s' % (
        record.get('remoteAddr') or environ.get('REMOTE_ADDR', '-'),
        record.get('userId') or record.get('tokenUserId') or '-',
        now.strftime('%d/%b/%Y:%H:%M:%S %z'),
        _quote(requestLine),
        status.split(' ', 1)[0] if status else '-',
        size or '-',
        _quote(redactUrl(environ.get('HTTP_REFERER', ''))),
        _quote(environ.get('HTTP_USER_AGENT', '')),
    )


class _LoggedResponse:
    def __init__(self, result, environ, response):
        self._result = result
        self._environ = environ
        self._response = response
        self._size = 0

    def __iter__(self):
        for chunk in self._result:
            self._size += len(chunk)
            yield chunk

    def close(self):
        try:
            if hasattr(self._result, 'close'):
                self._result.close()
        finally:
            try:
                logger.info(formatAccessLine(
                    self._environ, self._response.get('status'), self._size))
            except Exception:
                logger.exception('Could not write the access log line')


class AccessLogMiddleware:
    """
    WSGI middleware that writes one access log line per request, once the
    response body has been sent.
    """

    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        response = {}
        environ[ENVIRON_KEY] = {}

        def _startResponse(status, headers, exc_info=None):
            response['status'] = status
            return start_response(status, headers, exc_info)

        return _LoggedResponse(self.app(environ, _startResponse), environ, response)
