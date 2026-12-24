"""The client of HTTP requests (cerver 2.1b-28): HTTP/1.1 and HTTP/2, a pool of connections for each destination,
timeouts and redirects.

A client sends a request to an absolute url and waits for its whole response. Many threads can use the same client at
once; a request and its response belong to the thread that uses them.
"""

from ctypes import POINTER
from ctypes import c_bool
from ctypes import c_void_p, c_char_p, c_int, c_uint, c_uint8, c_size_t
from ctypes import byref, string_at
from typing import Any, TypeAlias

from ..lib import lib_function, lib_c_string

from ..tls.tls import TlsSettingsPointer

from .requests.methods import HttpRequestMethod

__all__ = [
	"HTTP_REQUEST_CLIENT_CONNECT_TIMEOUT", "HTTP_REQUEST_CLIENT_REQUEST_TIMEOUT",
	"HTTP_REQUEST_CLIENT_REDIRECTS", "HTTP_REQUEST_CLIENT_MAX_BODY_SIZE",
	"HTTP_REQUEST_CLIENT_POOL_SIZE", "HTTP_REQUEST_CLIENT_IDLE_TIMEOUT",
	"HttpRequestClientHttp2",
	"HTTP_REQUEST_CLIENT_HTTP2_ALPN", "HTTP_REQUEST_CLIENT_HTTP2_NEVER",
	"HTTP_REQUEST_CLIENT_HTTP2_PRIOR_KNOWLEDGE",
	"HttpRequestClientError",
	"HTTP_REQUEST_CLIENT_ERROR_NONE", "HTTP_REQUEST_CLIENT_ERROR_URL", "HTTP_REQUEST_CLIENT_ERROR_RESOLVE",
	"HTTP_REQUEST_CLIENT_ERROR_CONNECT", "HTTP_REQUEST_CLIENT_ERROR_TLS", "HTTP_REQUEST_CLIENT_ERROR_SEND",
	"HTTP_REQUEST_CLIENT_ERROR_RECEIVE", "HTTP_REQUEST_CLIENT_ERROR_TIMEOUT",
	"HTTP_REQUEST_CLIENT_ERROR_RESPONSE", "HTTP_REQUEST_CLIENT_ERROR_TOO_LARGE",
	"HTTP_REQUEST_CLIENT_ERROR_REDIRECTS", "HTTP_REQUEST_CLIENT_ERROR_RESET",
	"HTTP_REQUEST_CLIENT_ERROR_MEMORY",
	"HttpRequestClientProtocol",
	"HTTP_REQUEST_CLIENT_PROTOCOL_HTTP1", "HTTP_REQUEST_CLIENT_PROTOCOL_HTTP2",
	"http_request_client_error_to_string", "http_request_client_error_description",
	"http_request_client_create", "http_request_client_delete",
	"http_request_client_set_timeouts", "http_request_client_set_redirects",
	"http_request_client_set_max_body_size", "http_request_client_set_http2",
	"http_request_client_set_pool", "http_request_client_set_tls",
	"http_request_client_set_unclean_close",
	"http_request_client_request_create", "http_request_client_request_delete",
	"http_request_client_request_add_header", "http_request_client_request_set_body",
	"http_request_client_send",
	"http_request_client_response_delete", "http_request_client_response_status",
	"http_request_client_response_protocol", "http_request_client_response_header",
	"http_request_client_response_body", "http_request_client_response_url",
	"request_client_request", "request_client_send", "request_client_body"
]

# milliseconds
HTTP_REQUEST_CLIENT_CONNECT_TIMEOUT = 10000
HTTP_REQUEST_CLIENT_REQUEST_TIMEOUT = 30000

HTTP_REQUEST_CLIENT_REDIRECTS = 0

# bytes
HTTP_REQUEST_CLIENT_MAX_BODY_SIZE = 1 << 24

# the idle connections of each destination, and their milliseconds
HTTP_REQUEST_CLIENT_POOL_SIZE = 4
HTTP_REQUEST_CLIENT_IDLE_TIMEOUT = 30000

# how a client uses HTTP/2, a row of HTTP_REQUEST_CLIENT_HTTP2_MAP
HttpRequestClientHttp2: TypeAlias = c_int # type: ignore

HTTP_REQUEST_CLIENT_HTTP2_ALPN = 0
HTTP_REQUEST_CLIENT_HTTP2_NEVER = 1
HTTP_REQUEST_CLIENT_HTTP2_PRIOR_KNOWLEDGE = 2

# an error of a request, a row of HTTP_REQUEST_CLIENT_ERROR_MAP
HttpRequestClientError: TypeAlias = c_int # type: ignore

HTTP_REQUEST_CLIENT_ERROR_NONE = 0
HTTP_REQUEST_CLIENT_ERROR_URL = 1
HTTP_REQUEST_CLIENT_ERROR_RESOLVE = 2
HTTP_REQUEST_CLIENT_ERROR_CONNECT = 3
HTTP_REQUEST_CLIENT_ERROR_TLS = 4
HTTP_REQUEST_CLIENT_ERROR_SEND = 5
HTTP_REQUEST_CLIENT_ERROR_RECEIVE = 6
HTTP_REQUEST_CLIENT_ERROR_TIMEOUT = 7
HTTP_REQUEST_CLIENT_ERROR_RESPONSE = 8
HTTP_REQUEST_CLIENT_ERROR_TOO_LARGE = 9
HTTP_REQUEST_CLIENT_ERROR_REDIRECTS = 10
HTTP_REQUEST_CLIENT_ERROR_RESET = 11
HTTP_REQUEST_CLIENT_ERROR_MEMORY = 12

# the protocol of a response, a row of HTTP_REQUEST_CLIENT_PROTOCOL_MAP
HttpRequestClientProtocol: TypeAlias = c_int # type: ignore

HTTP_REQUEST_CLIENT_PROTOCOL_HTTP1 = 0
HTTP_REQUEST_CLIENT_PROTOCOL_HTTP2 = 1

http_request_client_error_to_string = lib_function (
	"http_request_client_error_to_string", [HttpRequestClientError], c_char_p,
	"""Returns the name of an error of a request, as bytes, b"Unknown" for a value out of the table."""
)

http_request_client_error_description = lib_function (
	"http_request_client_error_description", [HttpRequestClientError], c_char_p,
	"""Returns the description of an error of a request, as bytes, b"Unknown error" for a value out of the table."""
)

http_request_client_create = lib_function (
	"http_request_client_create", [], c_void_p,
	"""Creates a client with the values by default.

	Returns:
		The HttpRequestClient, deleted with http_request_client_delete (); None without memory.
	"""
)

http_request_client_delete = lib_function (
	"http_request_client_delete", [c_void_p], None,
	"""Deletes a client without requests in flight and closes the connections of its pool, None does nothing."""
)

http_request_client_set_timeouts = lib_function (
	"http_request_client_set_timeouts", [c_void_p, c_uint, c_uint], None,
	"""Sets the timeouts of a client.

	Args:
		client: The HttpRequestClient.
		connect_timeout: The milliseconds of a connect () and of the handshake of TLS, 0 keeps the current one.
		request_timeout: The milliseconds of a whole request, 0 keeps the current one.

	The resolution of the name of a host has the timeouts of the resolver of the system, not these ones.
	"""
)

http_request_client_set_redirects = lib_function (
	"http_request_client_set_redirects", [c_void_p, c_uint], None,
	"""Sets the redirects (301, 302, 303, 307 and 308) that a client follows.

	A redirect to another destination does not take the Authorization nor the Cookie of the request.

	Args:
		client: The HttpRequestClient.
		redirects: How many, 0 does not follow any: the response is the redirect.
	"""
)

http_request_client_set_max_body_size = lib_function (
	"http_request_client_set_max_body_size", [c_void_p, c_size_t], None,
	"""Sets the bytes of the largest body of a response, 0 keeps the current one."""
)

http_request_client_set_http2 = lib_function (
	"http_request_client_set_http2", [c_void_p, HttpRequestClientHttp2], None,
	"""Sets how a client uses HTTP/2, a HTTP_REQUEST_CLIENT_HTTP2_*; it goes before http_request_client_set_tls ()."""
)

http_request_client_set_pool = lib_function (
	"http_request_client_set_pool", [c_void_p, c_uint, c_uint], None,
	"""Sets the pool of the connections of a client.

	Args:
		client: The HttpRequestClient.
		size: The idle connections of each destination, 0 closes each one after its response.
		idle_timeout: The milliseconds that an idle connection stays, 0 keeps the current one.
	"""
)

http_request_client_set_tls = lib_function (
	"http_request_client_set_tls", [c_void_p, TlsSettingsPointer], c_uint8,
	"""Sets the settings of TLS of a client, that owns them, also when it fails.

	Its ALPN follows how the client uses HTTP/2 when the settings are set: http_request_client_set_http2 () goes
	before.

	Args:
		client: The HttpRequestClient.
		settings: The settings of tls_settings_create (), they must not be deleted after it.

	Returns:
		0 when the client uses them, 1 on error.
	"""
)

http_request_client_set_unclean_close = lib_function (
	"http_request_client_set_unclean_close", [c_void_p, c_bool], None,
	"""Sets whether a client takes as complete a response that ends with a connection of TLS that its server closed
	without a close_notify, since cerver 2.1b-35.

	Only the body of a response without Content-Length nor chunks ends with its connection. With TLS the close_notify
	tells that the server sent all of it: without one nothing tells that the body is whole. Some servers never send it.
	It is set before the client sends its requests.

	Args:
		client: The HttpRequestClient.
		tolerated: True takes the response as complete, False, the default, fails the request with
			HTTP_REQUEST_CLIENT_ERROR_RECEIVE.
	"""
)

http_request_client_request_create = lib_function (
	"http_request_client_request_create", [HttpRequestMethod, c_char_p], c_void_p,
	"""Creates a request.

	Args:
		method: A REQUEST_METHOD_*.
		url: The absolute url, http:// or https://, as bytes.

	Returns:
		The HttpRequestClientRequest, deleted with http_request_client_request_delete (); None for an invalid url
		or without memory.
	"""
)

http_request_client_request_delete = lib_function (
	"http_request_client_request_delete", [c_void_p], None,
	"""Deletes a request, None does nothing."""
)

http_request_client_request_add_header = lib_function (
	"http_request_client_request_add_header", [c_void_p, c_char_p, c_char_p], c_uint8,
	"""Adds a header to a request.

	The client writes Host, Content-Length, Connection and the pseudo-headers of HTTP/2 by itself: they can not be
	added.

	Args:
		request: The HttpRequestClientRequest.
		name: The name, as bytes.
		value: The value, as bytes.

	Returns:
		0 when it was added, 1 for a name or a value that is not valid, one that the client writes, or without memory.
	"""
)

http_request_client_request_set_body = lib_function (
	"http_request_client_request_set_body", [c_void_p, c_char_p, c_size_t], c_uint8,
	"""Sets the body of a request, copied.

	Args:
		request: The HttpRequestClientRequest.
		body: The bytes, None removes the body.
		length: The number of bytes.

	Returns:
		0 when it was set, 1 on error.
	"""
)

http_request_client_send = lib_function (
	"http_request_client_send", [c_void_p, c_void_p, POINTER (HttpRequestClientError)], c_void_p,
	"""Sends a request and waits for its whole response, use request_client_send ().

	Args:
		client: The HttpRequestClient.
		request: The HttpRequestClientRequest, that can be sent again.
		error: A pointer to a HttpRequestClientError that gets why there is no response, or None.

	Returns:
		The HttpRequestClientResponse, deleted with http_request_client_response_delete (); None on error.
	"""
)

http_request_client_response_delete = lib_function (
	"http_request_client_response_delete", [c_void_p], None,
	"""Deletes a response, None does nothing."""
)

http_request_client_response_status = lib_function (
	"http_request_client_response_status", [c_void_p], c_uint,
	"""Returns the status of a response, 0 for None."""
)

http_request_client_response_protocol = lib_function (
	"http_request_client_response_protocol", [c_void_p], HttpRequestClientProtocol,
	"""Returns the HTTP_REQUEST_CLIENT_PROTOCOL_* that a response arrived with."""
)

http_request_client_response_header = lib_function (
	"http_request_client_response_header", [c_void_p, c_char_p], c_char_p,
	"""Returns the value of the first header of a response with a name, in any case.

	Args:
		response: The HttpRequestClientResponse.
		name: The name, as bytes.

	Returns:
		The value, as bytes, None without one.
	"""
)

http_request_client_response_body = lib_function (
	"http_request_client_response_body", [c_void_p, POINTER (c_size_t)], c_void_p,
	"""Returns the address of the body of a response, that lives with it, use request_client_body ().

	Args:
		response: The HttpRequestClientResponse.
		length: A pointer to a c_size_t that gets its bytes, or None.

	Returns:
		The address, None without a body.
	"""
)

http_request_client_response_url = lib_function (
	"http_request_client_response_url", [c_void_p], c_char_p,
	"""Returns the url of a response, as bytes: the one of its request, or the one of the last redirect."""
)

def _c_string_is_whole (value: bytes | None) -> bool:
	"""Checks that C gets every byte of a value: a string of C ends in its first NUL."""
	return not (isinstance (value, bytes) and (b"\0" in value))

def _request_set (request: Any, headers: dict | None, body: str | bytes | None) -> int:
	failed = 0
	for name, value in (headers or dict ()).items ():
		c_name, c_value = lib_c_string (name), lib_c_string (value)
		if (_c_string_is_whole (c_name) and _c_string_is_whole (c_value)):
			failed |= http_request_client_request_add_header (request, c_name, c_value)

		else:
			failed = 1

	content = lib_c_string (body)
	if (content is not None):
		failed |= http_request_client_request_set_body (request, content, len (content))

	return failed

def request_client_request (
	method: int, url: str | bytes, headers: dict | None = None, body: str | bytes | None = None
) -> int | None:
	"""Creates a request with its headers and its body.

	Args:
		method: A REQUEST_METHOD_*.
		url: The absolute url, http:// or https://.
		headers: The values of the headers by their names.
		body: The body, None without one.

	Returns:
		The HttpRequestClientRequest, deleted with http_request_client_request_delete (); None when its url, a header
		or its body could not be set, also when the url or a header has a NUL.

	Raises:
		ctypes.ArgumentError: The url, a header or the body is not a str nor bytes.
		UnicodeEncodeError: A str has a lone surrogate.
	"""
	c_url = lib_c_string (url)
	request = http_request_client_request_create (method, c_url) if (_c_string_is_whole (c_url)) else None

	if (request):
		failed = 1
		try:
			failed = _request_set (request, headers, body)

		finally:
			if (failed):
				http_request_client_request_delete (request)

		if (failed):
			request = None

	return request

def request_client_send (client: Any, request: Any) -> tuple:
	"""Sends a request and waits for its whole response.

	Args:
		client: The HttpRequestClient.
		request: The HttpRequestClientRequest, that can be sent again.

	Returns:
		The HttpRequestClientResponse, deleted with http_request_client_response_delete (), None on error; and its
		HTTP_REQUEST_CLIENT_ERROR_*.
	"""
	error = HttpRequestClientError (HTTP_REQUEST_CLIENT_ERROR_NONE)
	response = http_request_client_send (client, request, byref (error))

	return response, error.value

def request_client_body (response: Any) -> bytes:
	"""Returns a copy of the body of a response.

	Args:
		response: The HttpRequestClientResponse.

	Returns:
		The bytes, b"" without a body.
	"""
	result = b""

	length = c_size_t (0)
	body = http_request_client_response_body (response, byref (length))
	if (body):
		result = string_at (body, length.value)

	return result
