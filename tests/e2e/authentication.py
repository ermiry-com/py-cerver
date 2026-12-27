"""A web server of the e2e tier whose custom authentication asks another service, with http_auth_request ().

Its groups api/remote and api/down have a route /private, with an authentication handler that sends the
Authorization of the request to a service: the one of api/remote asks e2e/service.py, the one of api/down asks a
port where nothing listens. The service decides with its status: a request is authenticated only when it answers 200, any other
status, or no answer, is a 401 of cerver. With an event loop the handler returns HTTP_AUTHENTICATION_PENDING and
the answer is decided in a thread of the pool; with threads it is decided inside the call.
The handler of api/ignored also asks the service, but it does not return the value of http_auth_request ().
The one of api/broken decides with a function that fails. The one of api/traced writes to the log, that is in JSON,
the trace id of the request that it decides.

Usage: authentication.py <port> <port of the service> <port without a service>
"""

import ctypes
import sys
from ctypes import c_char_p

from cerver import cerver_create_web, cerver_run, cerver_set_handler_type
from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_set_reusable_address_flags, cerver_set_thpool_n_threads
from cerver.callbacks import callback_wrap
from cerver.http import HTTP_HEADER_AUTHORIZATION, HTTP_ROUTE_AUTH_TYPE_CUSTOM, HTTP_STATUS_OK
from cerver.http import HttpAuthRequest, HttpAuthResponseHandler, HttpAuthenticationHandler
from cerver.http import REQUEST_METHOD_GET
from cerver.http import http_auth_request
from cerver.http import http_cerver_get, http_cerver_set_not_found_handler
from cerver.http import http_group_set_auth, http_group_set_authentication_handler
from cerver.http import http_request_get_header_string, http_send_response
from cerver.http import http_cerver_set_trace_context
from cerver.http import http_request_get_trace_id_string
from cerver.http.decorators import HttpGroup
from cerver.utils import LOG_FORMAT_JSON
from cerver.utils import cerver_log_set_format
from cerver.utils import cerver_log_traceback

from handler import handler_type
from handler import keep_alive_configure

AUTHENTICATION_NAME = b"pycerver-authentication"
AUTHENTICATION_THREADS = 2
AUTHENTICATION_CONNECTION_QUEUE = 16

SERVICE_URL = "http://127.0.0.1:{port}/verify"

AUTHORIZATION_NAME = "Authorization"

# the answer of a service that is not there is a refused connection, long before it
AUTHENTICATION_TIMEOUT_MILLISECONDS = 2048

AUTHENTICATED = 0
NOT_AUTHENTICATED = 1

def _verdict (http_receive, request, response, data) -> int:
	"""Authenticates the request only when the service answered 200."""
	return AUTHENTICATED if (response.contents.status == HTTP_STATUS_OK) else NOT_AUTHENTICATED

# cerver calls it after the handler returned, with an event loop
verdict = callback_wrap (_verdict, HttpAuthResponseHandler)

def _broken_verdict (http_receive, request, response, data) -> int:
	raise RuntimeError ("The answer can not be read")

broken_verdict = callback_wrap (_broken_verdict, HttpAuthResponseHandler)

def _traced_verdict (http_receive, request, response, data) -> int:
	cerver_log_traceback (ValueError (http_request_get_trace_id_string (request)), "The answer arrived:")

	return _verdict (http_receive, request, response, data)

traced_verdict = callback_wrap (_traced_verdict, HttpAuthResponseHandler)

def _ask (http_receive, request, url: bytes, on_response=verdict) -> int:
	"""Sends the Authorization of the request to the service, http_auth_request () copies the request."""
	authorization = http_request_get_header_string (request, HTTP_HEADER_AUTHORIZATION) or ""

	headers = (c_char_p * 1) (f"{AUTHORIZATION_NAME}: {authorization}".encode ("utf-8"))
	auth_request = HttpAuthRequest (
		REQUEST_METHOD_GET, url, headers, len (headers), None, 0, AUTHENTICATION_TIMEOUT_MILLISECONDS
	)

	return http_auth_request (http_receive, ctypes.byref (auth_request), on_response, None)

def _authentication (url: bytes):
	"""The authentication handler that asks the service of the url."""
	def authenticate (http_receive, request) -> int:
		return _ask (http_receive, request, url)

	return callback_wrap (authenticate, HttpAuthenticationHandler)

def _ignored_authentication (url: bytes):
	"""An authentication handler that asks the service, and that does not use what http_auth_request () returned."""
	def authenticate (http_receive, request) -> int:
		_ask (http_receive, request, url)

		return AUTHENTICATED

	return callback_wrap (authenticate, HttpAuthenticationHandler)

def _broken_authentication (url: bytes):
	"""An authentication handler whose answer is decided by a function that fails."""
	def authenticate (http_receive, request) -> int:
		return _ask (http_receive, request, url, broken_verdict)

	return callback_wrap (authenticate, HttpAuthenticationHandler)

def _traced_authentication (url: bytes):
	"""An authentication handler whose answer is decided by a function that writes to the log."""
	def authenticate (http_receive, request) -> int:
		return _ask (http_receive, request, url, traced_verdict)

	return callback_wrap (authenticate, HttpAuthenticationHandler)

def _group (http_cerver, path: str, port: int, authentication=_authentication) -> None:
	"""A group whose endpoints are authenticated by the service of the port."""
	group = HttpGroup.create (http_cerver, path)
	http_group_set_auth (group.group, HTTP_ROUTE_AUTH_TYPE_CUSTOM)

	url = SERVICE_URL.format (port=port).encode ("utf-8")
	http_group_set_authentication_handler (group.group, authentication (url))

	@group.get ("private")
	def private_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"authenticated": True, "trace": http_request_get_trace_id_string (request)})

def _routes (http_cerver, service_port: int, down_port: int) -> None:
	_group (http_cerver, "api/remote", service_port)
	_group (http_cerver, "api/down", down_port)
	_group (http_cerver, "api/ignored", service_port, _ignored_authentication)
	_group (http_cerver, "api/broken", service_port, _broken_authentication)
	_group (http_cerver, "api/traced", service_port, _traced_authentication)

def main (port: int, service_port: int, down_port: int) -> int:
	cerver_log_set_format (LOG_FORMAT_JSON)

	# without it, the log writes nothing
	cerver_init ()

	cerver = cerver_create_web (AUTHENTICATION_NAME, port, AUTHENTICATION_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, handler_type ())
	cerver_set_thpool_n_threads (cerver, AUTHENTICATION_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	http_cerver = http_cerver_get (cerver)
	keep_alive_configure (http_cerver)
	http_cerver_set_trace_context (http_cerver, True)
	http_cerver_set_not_found_handler (http_cerver)

	_routes (http_cerver, service_port, down_port)

	result = cerver_run (cerver)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main (int (sys.argv[1]), int (sys.argv[2]), int (sys.argv[3])))
