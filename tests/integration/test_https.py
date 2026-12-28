"""The redirection to https of a listener and HSTS, on a real web cerver that never starts."""

import pytest

from cerver import CERVER_LISTENER_MAIN
from cerver import cerver_create_web
from cerver import cerver_teardown
from cerver import listener_add
from cerver.http import HTTP_HSTS_PRELOAD_MAX_AGE
from cerver.http import HTTP_HTTPS_PORT
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_hsts
from cerver.http import http_cerver_set_https_redirect

pytestmark = [pytest.mark.integration]

CERVER_NAME = b"pycerver-https-test"
CERVER_PORT = 5994
OTHER_PORT = 5995
CERVER_CONNECTION_QUEUE = 4

HOST = b"example.com"
SECURE_PORT = 8443

UNKNOWN_LISTENER = 8

SHORT_MAX_AGE = 300

@pytest.fixture
def cerver ():
	result = cerver_create_web (CERVER_NAME, CERVER_PORT, CERVER_CONNECTION_QUEUE)
	yield result
	cerver_teardown (result)

class TestHttpsRedirect:

	@pytest.mark.parametrize ("port", [0, HTTP_HTTPS_PORT, SECURE_PORT])
	def test_main_listener (self, cerver, port):
		assert http_cerver_set_https_redirect (http_cerver_get (cerver), CERVER_LISTENER_MAIN, HOST, port) == 0

	def test_listener_that_was_added (self, cerver):
		listener = listener_add (cerver, OTHER_PORT)

		assert http_cerver_set_https_redirect (http_cerver_get (cerver), listener, HOST, SECURE_PORT) == 0

	@pytest.mark.parametrize ("host", [None, b"", b"example.com/path", b"example.com\r\nX-Header: value"])
	def test_host_that_is_not_valid (self, cerver, host):
		assert http_cerver_set_https_redirect (http_cerver_get (cerver), CERVER_LISTENER_MAIN, host, SECURE_PORT) == 1

	def test_listener_that_does_not_exist (self, cerver):
		assert http_cerver_set_https_redirect (http_cerver_get (cerver), UNKNOWN_LISTENER, HOST, SECURE_PORT) == 1

class TestHsts:

	def test_settings (self, cerver):
		http_cerver = http_cerver_get (cerver)

		assert http_cerver_set_hsts (http_cerver, SHORT_MAX_AGE, False, False) == 0
		assert http_cerver_set_hsts (http_cerver, HTTP_HSTS_PRELOAD_MAX_AGE, True, True) == 0

	def test_preload_without_what_it_needs (self, cerver):
		http_cerver = http_cerver_get (cerver)

		assert http_cerver_set_hsts (http_cerver, SHORT_MAX_AGE, True, True) == 1
		assert http_cerver_set_hsts (http_cerver, HTTP_HSTS_PRELOAD_MAX_AGE, False, True) == 1
