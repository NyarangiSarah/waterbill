import pytest
from modules.auth.stage10_origin import trusted_staging_origin

@pytest.mark.parametrize('configured,origin,host,secure', [
    (None, 'https://secure.test', 'https://secure.test/', True),
    ('http://secure.test', 'http://secure.test', 'http://secure.test/', False),
    ('https://secure.test', 'https://evil.test', 'https://secure.test/', True),
    ('https://secure.test', 'https://secure.test', 'https://evil.test/', True),
    ('https://secure.test/', 'https://secure.test/', 'https://secure.test/', True),
    ('https://user:password@secure.test', 'https://user:password@secure.test',
     'https://user:password@secure.test/', True),
    ('https://secure.test/admin', 'https://secure.test/admin', 'https://secure.test/admin/', True),
    ('https://secure.test', 'https://secure.test', 'https://secure.test/', False),
    ('https://secure.test', 'https://secure.test', None, True),
    ('https://secure.test', 'https://secure.test', 'https://SECURE.TEST/', True),
])
def test_untrusted_origin_context_fails_closed(configured,origin,host,secure):
    assert not trusted_staging_origin(configured,origin,host,secure)


def test_exact_independently_configured_https_origin_is_required():
    assert trusted_staging_origin('https://staging.internal.example.com',
                                  'https://staging.internal.example.com',
                                  'https://staging.internal.example.com/', True)
