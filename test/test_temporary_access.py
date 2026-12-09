import pytest

from girder.constants import TokenScope
from girder.models.setting import Setting
from girder.models.token import Token
from girder.models.user import User
from girder.settings import SettingKey
from pytest_girder.assertions import assertStatus, assertStatusOk


def _requestTemporaryToken(server, user):
    """Request a temporary access email and return the token it would contain."""
    resp = server.request('/user/password/temporary', method='PUT',
                          params={'email': user['email']})
    assertStatusOk(resp)
    token = Token().findOne({'userId': user['_id'], 'scope': TokenScope.TEMPORARY_USER_AUTH})
    assert token is not None
    return token


def _exchangeTemporaryToken(server, user, token):
    return server.request('/user/password/temporary/%s' % user['_id'],
                          params={'token': token['_id']})


def _passwordLogin(server, user):
    return server.request('/user/authentication', basicAuth='%s:password' % user['login'])


def testTemporaryAccessEnabledUser(server, user, email_stdout):
    token = _requestTemporaryToken(server, user)
    resp = _exchangeTemporaryToken(server, user, token)
    assertStatusOk(resp)
    assert resp.json['user']['_id'] == str(user['_id'])
    assert resp.json['authToken']['temporary'] is True

    # The issued session is usable
    resp = server.request('/user/me', token=resp.json['authToken']['token'])
    assertStatusOk(resp)
    assert resp.json['login'] == user['login']


def testTemporaryAccessDisabledUser(server, user, email_stdout):
    user['status'] = 'disabled'
    user = User().save(user)
    resp = _passwordLogin(server, user)
    assertStatus(resp, 401)
    assert resp.json['message'] == 'Account is disabled.'

    token = _requestTemporaryToken(server, user)
    resp = _exchangeTemporaryToken(server, user, token)
    assertStatus(resp, 401)
    assert resp.json['message'] == 'Account is disabled.'
    assert 'authToken' not in resp.json
    assert 'girderToken' not in resp.cookie
    # No session token should have been created for the disabled account
    assert Token().findOne({'userId': user['_id'], 'scope': TokenScope.USER_AUTH}) is None

    # Re-enabling the account allows the temporary token to be used
    user['status'] = 'enabled'
    user = User().save(user)
    resp = _exchangeTemporaryToken(server, user, token)
    assertStatusOk(resp)


def testTemporaryAccessPendingUser(server, admin, email_stdout):
    Setting().set(SettingKey.REGISTRATION_POLICY, 'approve')
    user = User().createUser(
        email='pending@girder.test', login='pending', firstName='Pending',
        lastName='User', password='password', admin=False)
    assert user['status'] == 'pending'
    resp = _passwordLogin(server, user)
    assertStatus(resp, 401)
    assert resp.json['message'] == 'Account approval required.'

    token = _requestTemporaryToken(server, user)
    resp = _exchangeTemporaryToken(server, user, token)
    assertStatus(resp, 401)
    assert resp.json['message'] == 'Account approval required.'
    assert 'authToken' not in resp.json
    assert Token().findOne({'userId': user['_id'], 'scope': TokenScope.USER_AUTH}) is None

    # Once an admin approves the account, the temporary token works
    user['status'] = 'enabled'
    user = User().save(user)
    resp = _exchangeTemporaryToken(server, user, token)
    assertStatusOk(resp)


@pytest.mark.parametrize('emailVerification', ['optional', 'required'])
def testTemporaryAccessUnverifiedEmail(server, admin, email_stdout, emailVerification):
    Setting().set(SettingKey.EMAIL_VERIFICATION, emailVerification)
    user = User().createUser(
        email='unverified@girder.test', login='unverified', firstName='Unverified',
        lastName='User', password='password', admin=False)
    assert user['emailVerified'] is False

    token = _requestTemporaryToken(server, user)
    resp = _exchangeTemporaryToken(server, user, token)
    if emailVerification == 'required':
        assertStatus(resp, 401)
        assert resp.json['message'] == 'Email verification required.'
    else:
        assertStatusOk(resp)
