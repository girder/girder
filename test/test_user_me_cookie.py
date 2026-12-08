import datetime

import pytest

from girder.constants import TokenScope
from girder.models.api_key import ApiKey
from girder.models.token import Token
from pytest_girder.assertions import assertStatusOk


def _getMe(server, token, cookie=None):
    resp = server.request(path='/user/me', token=token, cookie=cookie)
    assertStatusOk(resp)
    return resp


def testCookieSentWhenMissing(server, user):
    token = Token().createToken(user)
    resp = _getMe(server, token)
    assert resp.json['_id'] == str(user['_id'])
    assert resp.cookie['girderToken'].value == token['_id']
    assert resp.cookie['girderToken']['httponly'] is True
    assert resp.cookie['girderToken']['samesite'] == 'Lax'


def testCookieReplacedWhenItBelongsToAnotherUser(server, user, admin):
    token = Token().createToken(user)
    otherToken = Token().createToken(admin)
    resp = _getMe(server, token, cookie='girderToken=%s' % otherToken['_id'])
    assert resp.json['_id'] == str(user['_id'])
    assert resp.cookie['girderToken'].value == token['_id']


def testCookieLifetimeMatchesToken(server, user):
    token = Token().createToken(user, days=2)
    resp = _getMe(server, token)
    # Seconds from now, not the full cookie lifetime setting
    remaining = token['expires'] - datetime.datetime.now(datetime.timezone.utc)
    assert abs(resp.cookie['girderToken']['expires'] - remaining.total_seconds()) < 60


def testCookieUntouchedWhenInSync(server, user):
    token = Token().createToken(user)
    resp = _getMe(server, token, cookie='girderToken=%s' % token['_id'])
    assert 'girderToken' not in resp.cookie


def testCookieUntouchedWithoutHeaderToken(server, user):
    token = Token().createToken(user)
    resp = server.request(path='/user/me', params={'token': token['_id']})
    assertStatusOk(resp)
    assert resp.json['_id'] == str(user['_id'])
    assert 'girderToken' not in resp.cookie


def testCookieUntouchedWhenAnonymous(server):
    resp = server.request(path='/user/me')
    assertStatusOk(resp)
    assert resp.json is None
    assert 'girderToken' not in resp.cookie


@pytest.mark.parametrize('scope', [
    [TokenScope.USER_INFO_READ],
    [TokenScope.USER_INFO_READ, TokenScope.DATA_READ],
])
def testCookieUntouchedForRestrictedToken(server, user, scope):
    token = Token().createToken(user, scope=scope)
    resp = _getMe(server, token)
    assert resp.json['_id'] == str(user['_id'])
    assert 'girderToken' not in resp.cookie


def testCookieUntouchedForApiKeyToken(server, user):
    apiKey = ApiKey().createApiKey(user, name='test')
    token = ApiKey().createToken(apiKey['key'])[1]
    resp = _getMe(server, token)
    assert resp.json['_id'] == str(user['_id'])
    assert 'girderToken' not in resp.cookie
