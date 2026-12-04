from urllib.parse import urlparse

from girder.exceptions import ValidationException
from girder.utility import setting_utilities


class PluginSettings:
    PROVIDERS_ENABLED = 'oauth.providers_enabled'
    IGNORE_REGISTRATION_POLICY = 'oauth.ignore_registration_policy'
    ALLOWED_REDIRECTS = 'oauth.allowed_redirects'

    GOOGLE_CLIENT_ID = 'oauth.google_client_id'
    GOOGLE_CLIENT_SECRET = 'oauth.google_client_secret'

    GLOBUS_CLIENT_ID = 'oauth.globus_client_id'
    GLOBUS_CLIENT_SECRET = 'oauth.globus_client_secret'

    GITHUB_CLIENT_ID = 'oauth.github_client_id'
    GITHUB_CLIENT_SECRET = 'oauth.github_client_secret'

    LINKEDIN_CLIENT_ID = 'oauth.linkedin_client_id'
    LINKEDIN_CLIENT_SECRET = 'oauth.linkedin_client_secret'

    BITBUCKET_CLIENT_ID = 'oauth.bitbucket_client_id'
    BITBUCKET_CLIENT_SECRET = 'oauth.bitbucket_client_secret'

    MICROSOFT_CLIENT_ID = 'oauth.microsoft_client_id'
    MICROSOFT_CLIENT_SECRET = 'oauth.microsoft_client_secret'
    MICROSOFT_TENANT_ID = 'oauth.microsoft_tenant_id'

    BOX_CLIENT_ID = 'oauth.box_client_id'
    BOX_CLIENT_SECRET = 'oauth.box_client_secret'

    CILOGON_CLIENT_ID = 'oauth.cilogon_client_id'
    CILOGON_CLIENT_SECRET = 'oauth.cilogon_client_secret'


@setting_utilities.default(PluginSettings.PROVIDERS_ENABLED)
def _defaultProvidersEnabled():
    return []


@setting_utilities.default(PluginSettings.IGNORE_REGISTRATION_POLICY)
def _defaultIgnoreRegistrationPolicy():
    return False


@setting_utilities.default(PluginSettings.ALLOWED_REDIRECTS)
def _defaultAllowedRedirects():
    return []


@setting_utilities.default({
    PluginSettings.GOOGLE_CLIENT_ID,
    PluginSettings.GLOBUS_CLIENT_ID,
    PluginSettings.GITHUB_CLIENT_ID,
    PluginSettings.LINKEDIN_CLIENT_ID,
    PluginSettings.BITBUCKET_CLIENT_ID,
    PluginSettings.MICROSOFT_CLIENT_ID,
    PluginSettings.BOX_CLIENT_ID,
    PluginSettings.CILOGON_CLIENT_ID,
    PluginSettings.GOOGLE_CLIENT_SECRET,
    PluginSettings.GLOBUS_CLIENT_SECRET,
    PluginSettings.GITHUB_CLIENT_SECRET,
    PluginSettings.LINKEDIN_CLIENT_SECRET,
    PluginSettings.BITBUCKET_CLIENT_SECRET,
    PluginSettings.MICROSOFT_CLIENT_SECRET,
    PluginSettings.BOX_CLIENT_SECRET,
    PluginSettings.CILOGON_CLIENT_SECRET,
    PluginSettings.MICROSOFT_TENANT_ID,
})
def _defaultOtherSettings():
    return ''


@setting_utilities.validator(PluginSettings.PROVIDERS_ENABLED)
def _validateProvidersEnabled(doc):
    if not isinstance(doc['value'], (list, tuple)):
        raise ValidationException('The enabled providers must be a list.', 'value')


@setting_utilities.validator(PluginSettings.IGNORE_REGISTRATION_POLICY)
def _validateIgnoreRegistrationPolicy(doc):
    if not isinstance(doc['value'], bool):
        raise ValidationException('Ignore registration policy setting must be boolean.', 'value')


@setting_utilities.validator(PluginSettings.ALLOWED_REDIRECTS)
def _validateAllowedRedirects(doc):
    """
    Validate the list of prefixes an OAuth login may redirect back to.

    Each entry is either an absolute ``http(s)://host[/path]`` prefix or a
    custom scheme such as ``org.example.app://`` for a native client. A bare
    host is rejected rather than guessed at: an ambiguous entry in an
    allowlist is worse than one that fails loudly when it is set.
    """
    value = doc['value']
    if not isinstance(value, (list, tuple)):
        raise ValidationException('Allowed redirects must be a list.', 'value')

    for entry in value:
        if not isinstance(entry, str):
            raise ValidationException('Each allowed redirect must be a string.', 'value')
        parsed = urlparse(entry)
        if not parsed.scheme:
            raise ValidationException(
                'Allowed redirect "%s" must include a scheme, e.g. '
                'https://example.com/path or org.example.app://.' % entry, 'value')
        if parsed.scheme in ('http', 'https') and not parsed.netloc:
            raise ValidationException(
                'Allowed redirect "%s" must include a host.' % entry, 'value')
        if '@' in parsed.netloc:
            raise ValidationException(
                'Allowed redirect "%s" must not contain credentials.' % entry, 'value')


@setting_utilities.validator({
    PluginSettings.GOOGLE_CLIENT_ID,
    PluginSettings.GLOBUS_CLIENT_ID,
    PluginSettings.GITHUB_CLIENT_ID,
    PluginSettings.LINKEDIN_CLIENT_ID,
    PluginSettings.BITBUCKET_CLIENT_ID,
    PluginSettings.MICROSOFT_CLIENT_ID,
    PluginSettings.BOX_CLIENT_ID,
    PluginSettings.CILOGON_CLIENT_ID,
    PluginSettings.GOOGLE_CLIENT_SECRET,
    PluginSettings.GLOBUS_CLIENT_SECRET,
    PluginSettings.GITHUB_CLIENT_SECRET,
    PluginSettings.LINKEDIN_CLIENT_SECRET,
    PluginSettings.BITBUCKET_CLIENT_SECRET,
    PluginSettings.MICROSOFT_CLIENT_SECRET,
    PluginSettings.BOX_CLIENT_SECRET,
    PluginSettings.CILOGON_CLIENT_SECRET,
    PluginSettings.MICROSOFT_TENANT_ID,
})
def _validateOtherSettings(doc):
    pass
