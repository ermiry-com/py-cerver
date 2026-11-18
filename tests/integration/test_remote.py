"""The remote authentication (cerver 2.1b-24): the bindings of http_auth_request (), its constants and a request
that fails without the receive of an authentication.
"""

import ctypes
import pytest

from cerver.http import HTTP_AUTHENTICATION_PENDING, HTTP_AUTH_REQUEST_DEFAULT_TIMEOUT_MILLISECONDS
from cerver.http import HTTP_AUTH_RESPONSE_MAX_BODY_SIZE, HTTP_AUTH_REQUEST_MAX_HEADERS
from cerver.http import HttpAuthRequest, HttpAuthResponseHandler, http_auth_request
from cerver.http import REQUEST_METHOD_GET

pytestmark = [pytest.mark.integration]

UNREACHABLE_URL = b"http://127.0.0.1:1/"

@HttpAuthResponseHandler
def _never_answered (http_receive, request, response, data):
	return 0

class TestRemote:

	def test_constants (self):
		assert HTTP_AUTHENTICATION_PENDING == 2
		assert HTTP_AUTH_REQUEST_DEFAULT_TIMEOUT_MILLISECONDS == (1 << 12)
		assert HTTP_AUTH_RESPONSE_MAX_BODY_SIZE == (1 << 16)
		assert HTTP_AUTH_REQUEST_MAX_HEADERS == (1 << 4)

	# a request without the receive of its authentication is never sent
	def test_without_a_receive_fails (self):
		request = HttpAuthRequest (REQUEST_METHOD_GET, UNREACHABLE_URL, None, 0, None, 0, 0)

		assert http_auth_request (None, ctypes.byref (request), _never_answered, None) == 1
