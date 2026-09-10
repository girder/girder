import datetime
import logging
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import cherrypy

from girder import events
from girder.api import access
from girder.api.describe import Description, autoDescribeRoute
from girder.api.rest import Resource
from girder.constants import AccessType
from girder.exceptions import AccessException, RestException
from girder.models.setting import Setting
from girder.models.token import Token
from girder.models.user import User

from . import providers
from .settings import PluginSettings

logger = logging.getLogger(__name__)


class OAuth(Resource):
    def __init__(self):
        super().__init__()
        self.resourceName = 'oauth'

        self.route('GET', ('provider',), self.listProviders)
        self.route('GET', (':provider', 'callback'), self.callback)

    @staticmethod
    def _redirectIsAllowed(redirect, allowed):
        """
        Test one redirect target against one allowlist entry.

        Both are compared as parsed URLs rather than as strings, so that
        ``https://evil.com/?x=https://good.com`` does not pass for an entry of
        ``https://good.com``, and ``https://good.com.evil.com`` does not pass
        either. A custom scheme (a native client's ``org.example.app://``)
        matches on the scheme alone, since the rest of such a URL is the
        client's own business.
        """
        target = urlparse(redirect)
        entry = urlparse(allowed)

        if target.scheme.lower() != entry.scheme.lower():
            return False

        if entry.scheme.lower() not in ('http', 'https'):
            return True

        # Credentials in the target are refused outright: they are a way to
        # make a hostile host look like an allowed one to a person reading it.
        if '@' in target.netloc:
            return False
        if target.netloc.lower() != entry.netloc.lower():
            return False

        entryPath = entry.path.rstrip('/')
        if not entryPath:
            return True
        targetPath = target.path.rstrip('/')
        return targetPath == entryPath or targetPath.startswith(entryPath + '/')

    def _validateRedirect(self, redirect):
        """
        Refuse a redirect target that is not on the allowlist.

        The OAuth callback hands the session token it just minted to this URL,
        so an unvalidated value lets any site walk a user through a genuine
        login here and collect the resulting credential.

        An empty allowlist allows everything, because that is every existing
        deployment's configuration and a login that stops working on upgrade
        gets the protection reverted rather than configured. It warns instead,
        so the permissive default is discoverable.
        """
        allowed = Setting().get(PluginSettings.ALLOWED_REDIRECTS)
        if not allowed:
            logger.warning(
                'OAuth redirect "%s" was not checked: %s is empty, so any redirect target '
                'is accepted and the token it receives is exposed to it. Set that setting '
                'to the URL prefixes your clients actually use.',
                redirect, PluginSettings.ALLOWED_REDIRECTS)
            return

        if not any(self._redirectIsAllowed(redirect, entry) for entry in allowed):
            raise RestException(
                'Redirect "%s" is not allowed. Add its URL prefix to the %s setting.'
                % (redirect, PluginSettings.ALLOWED_REDIRECTS))

    def _createStateToken(self, redirect):
        csrfToken = Token().createToken(days=0.25)

        # The delimiter is arbitrary, but a dot doesn't need to be URL-encoded
        state = '%s.%s' % (csrfToken['_id'], redirect)
        return state

    def _validateCsrfToken(self, state):
        """
        Tests the CSRF token value in the cookie to authenticate the user as
        the originator of the OAuth2 login. Raises a RestException if the token
        is invalid.
        """
        csrfTokenId, _, redirect = state.partition('.')

        token = Token().load(csrfTokenId, objectId=False, level=AccessType.READ)
        if token is None:
            raise RestException('Invalid CSRF token (state="%s").' % state, code=403)

        Token().remove(token)

        if token['expires'] < datetime.datetime.now(datetime.timezone.utc):
            raise RestException('Expired CSRF token (state="%s").' % state,
                                code=403)

        if not redirect:
            raise RestException('No redirect location (state="%s").' % state)

        return redirect

    @staticmethod
    def _add_qparam_to_url(url, key, value):
        parsed = urlparse(url)
        query_params = parse_qs(parsed.query)
        query_params[key] = value
        encoded_query_params = urlencode(query_params)
        return urlunparse((
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            encoded_query_params,
            parsed.fragment,
        ))

    @access.public
    @autoDescribeRoute(
        Description('Get the list of enabled OAuth2 providers and their URLs.')
        .notes('By default, returns an object mapping names of providers to '
               'the appropriate URL.')
        .param('redirect', 'Where the user should be redirected upon completion'
               ' of the OAuth2 flow.')
        .param('list', 'Whether to return the providers as an ordered list.',
               required=False, dataType='boolean', default=False)
    )
    def listProviders(self, redirect, list):
        self._validateRedirect(redirect)
        enabledNames = Setting().get(PluginSettings.PROVIDERS_ENABLED)

        enabledProviders = [
            provider
            for providerName, provider in providers.idMap.items()
            if providerName in enabledNames
        ]
        if enabledProviders:
            state = self._createStateToken(redirect)
        else:
            state = None

        if list:
            return [
                {
                    'id': provider.getProviderName(external=False),
                    'name': provider.getProviderName(external=True),
                    'url': provider.getUrl(state)
                }
                for provider in enabledProviders
            ]
        else:
            return {
                provider.getProviderName(external=True): provider.getUrl(state)
                for provider in enabledProviders
            }

    @access.public
    @autoDescribeRoute(
        Description('Callback called by OAuth providers.')
        .param('provider', 'The provider name.', paramType='path')
        .param('state', 'Opaque state string.', required=False)
        .param('code', 'Authorization code from provider.', required=False)
        .param('error', 'Error message from provider.', required=False),
        hide=True
    )
    def callback(self, provider, state, code, error):
        if error is not None:
            raise RestException("Provider returned error: '%s'." % error, code=502)

        self.requireParams({'state': state, 'code': code})

        providerName = provider
        provider = providers.idMap.get(providerName)
        if not provider:
            raise RestException('Unknown provider "%s".' % providerName)

        redirect = self._validateCsrfToken(state)
        # Checked again here, at the point the token is released: the state
        # token proves this flow started on this server, not that its
        # destination is still one we are willing to hand a token to.
        self._validateRedirect(redirect)

        providerObj = provider(cherrypy.url())
        token = providerObj.getToken(code)

        event = events.trigger('oauth.auth_callback.before', {
            'provider': provider,
            'token': token
        })
        if event.defaultPrevented:
            raise cherrypy.HTTPRedirect(redirect)

        user = providerObj.getUser(token)
        try:
            User().verifyLogin(user)
        except AccessException as e:
            updated_redirect = self._add_qparam_to_url(redirect, 'error', e.extra)
            raise cherrypy.HTTPRedirect(updated_redirect)

        event = events.trigger('oauth.auth_callback.after', {
            'provider': provider,
            'token': token,
            'user': user
        })
        if event.defaultPrevented:
            raise cherrypy.HTTPRedirect(redirect)

        token = Token().createToken(user)
        token_id = str(token['_id'])

        # Set `girderToken` in the query params of the redirect URL
        updated_redirect = self._add_qparam_to_url(redirect, 'girderToken', token_id)

        # The cookie is still used for e.g. file downloads. Send it from the server
        # to support HttpOnly usage.
        self.sendAuthTokenCookie(token=token)

        raise cherrypy.HTTPRedirect(updated_redirect)
