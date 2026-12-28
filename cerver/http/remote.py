"""The remote authentication: a custom authentication that asks another service by HTTP (cerver built with CURL=1).

With CERVER_HANDLER_TYPE_EVENTS the request waits in the loop of its connection without a thread of the pool,
and its on_response () runs in a thread of the pool when the answer arrives; with threads it is sent and answered
in the thread of the authentication.
"""

from ctypes import CFUNCTYPE, POINTER, Structure
from ctypes import c_char_p, c_int, c_size_t, c_uint, c_void_p
from typing import TypeAlias

from ..callbacks import callback_authentication, callback_failures
from ..lib import lib_function

__all__ = [
	"HTTP_AUTHENTICATION_PENDING", "HTTP_AUTH_REQUEST_DEFAULT_TIMEOUT_MILLISECONDS",
	"HTTP_AUTH_RESPONSE_MAX_BODY_SIZE", "HTTP_AUTH_REQUEST_MAX_HEADERS",
	"HttpAuthRequest", "HttpAuthRequestPointer", "HttpAuthResponse", "HttpAuthResponsePointer",
	"HttpAuthResponseHandler", "http_auth_request"
]

# what an authentication handler returns while its request waits in the event loop
HTTP_AUTHENTICATION_PENDING = 2

# the default milliseconds that a request waits for its answer: 2^12
HTTP_AUTH_REQUEST_DEFAULT_TIMEOUT_MILLISECONDS = 4096

# the most bytes of the body of an answer: 2^16, a longer one fails its request
HTTP_AUTH_RESPONSE_MAX_BODY_SIZE = 65536

# the most headers of a request
HTTP_AUTH_REQUEST_MAX_HEADERS = 16

class HttpAuthRequest (Structure):
	"""The request to the service, ``HttpAuthRequest``; http_auth_request () copies it.

	Attributes:
		method: Its method, a REQUEST_METHOD_* value.
		url: Its URL, with http:// or https://, as bytes.
		headers: Its headers, an array of bytes "Name: value", None without them.
		n_headers: How many headers, up to HTTP_AUTH_REQUEST_MAX_HEADERS.
		body: Its body as bytes, None without one.
		body_size: The bytes of its body.
		timeout_milliseconds: How long it waits for its answer, 0 for the default.
	"""

	_fields_ = [
		("method", c_int),
		("url", c_char_p),
		("headers", POINTER (c_char_p)),
		("n_headers", c_size_t),
		("body", c_char_p),
		("body_size", c_size_t),
		("timeout_milliseconds", c_uint)
	]

HttpAuthRequestPointer: TypeAlias = POINTER (HttpAuthRequest) # type: ignore

class HttpAuthResponse (Structure):
	"""The answer of the service, ``HttpAuthResponse``, that only lives while on_response () runs.

	Attributes:
		status: Its status; 0 when the request failed (no answer in time, a service that is not there, a body too
			long, or a loop that stops).
		body: Its body as bytes, empty without one.
		body_size: The bytes of its body.
	"""

	_fields_ = [
		("status", c_uint),
		("body", c_char_p),
		("body_size", c_size_t)
	]

HttpAuthResponsePointer: TypeAlias = POINTER (HttpAuthResponse) # type: ignore

# what decides with the answer: (http_receive, request, response, data) returns 0 when the request is authenticated
HttpAuthResponseHandler: TypeAlias = CFUNCTYPE (c_uint, c_void_p, c_void_p, HttpAuthResponsePointer, c_void_p) # type: ignore

# with callback_wrap (), a function that fails or returns False rejects the request
callback_failures[HttpAuthResponseHandler] = (1, callback_authentication)

http_auth_request = lib_function (
	"http_auth_request", [c_void_p, HttpAuthRequestPointer, c_void_p, c_void_p], c_uint,
	"""Sends a request to another service from the authentication handler of a route, and decides with its answer.

	The handler returns its value as it is: when it is HTTP_AUTHENTICATION_PENDING, with any other value its request
	is rejected (cerver 2.1b-35).

	Args:
		http_receive: The receive of the request that is authenticated.
		request: A pointer to the HttpAuthRequest, copied.
		on_response: An HttpAuthResponseHandler kept by the caller until it runs.
		data: Its data, it must live until on_response () runs.

	Returns:
		HTTP_AUTHENTICATION_PENDING when the request waits in the event loop (the handler returns it), 0 when the
		answer authenticated the request, 1 when it did not, or without CURL=1.
	"""
)
