"""The body of a request."""

import json
import os

from collections.abc import Iterator
from ctypes import c_void_p, c_char_p, c_bool, c_size_t, c_ssize_t
from ctypes import create_string_buffer, get_errno

from ...lib import lib_function

from ...types.string import StringPointer, string_bytes

__all__ = [
	"http_request_get_body", "http_request_get_body_values", "http_request_body_get_value",
	"http_request_get_body_json",
	"HTTP_REQUEST_BODY_PIECE_SIZE",
	"http_request_body_is_streaming", "http_request_body_read", "http_request_body_stream"
]

# the most bytes of each piece of http_request_body_stream (): 2^16
HTTP_REQUEST_BODY_PIECE_SIZE = 65536

http_request_get_body = lib_function (
	"http_request_get_body", [c_void_p], StringPointer,
	"""Returns the body of the request.

	Args:
		http_request: The request.

	Returns:
		A StringPointer, NULL when the request has no body.
	"""
)

http_request_get_body_values = lib_function (
	"http_request_get_body_values", [c_void_p], c_void_p,
	"""Returns the pairs of an x-www-form-urlencoded body.

	Args:
		http_request: The request.

	Returns:
		The pairs, None if the body is not a form.
	"""
)

http_request_body_get_value = lib_function (
	"http_request_body_get_value", [c_void_p, c_char_p], StringPointer,
	"""Returns the value of a key of an x-www-form-urlencoded body.

	Args:
		http_request: The request.
		key: The key, as bytes.

	Returns:
		A StringPointer, NULL if the body does not have the key.
	"""
)

def http_request_get_body_json (request: int) -> dict | None:
	"""Returns the JSON body of the request as a dict.

	Args:
		request: The request.

	Returns:
		The body, None when the request has no body, it is not JSON or it is not an object.
	"""
	result = None

	# a NULL pointer of ctypes is falsy, never None
	body = string_bytes (http_request_get_body (request))
	if (body):
		try:
			loaded = json.loads (body)
			if (isinstance (loaded, dict)):
				result = loaded

		# a body with thousands of levels is not a ValueError
		except (ValueError, RecursionError):
			pass

	return result

http_request_body_is_streaming = lib_function (
	"http_request_body_is_streaming", [c_void_p], c_bool,
	"""Returns whether the handler of a request reads its body by pieces, since cerver 2.1b-31.

	Its endpoint asked for it with http_endpoint_set_body_streaming (); an event loop ignored it for the requests of
	HTTP/1.1 before cerver 2.1b-34.

	Args:
		http_request: The request.

	Returns:
		True to read it with http_request_body_read (), False to use http_request_get_body ().
	"""
)

http_request_body_read = lib_function (
	"http_request_body_read", [c_void_p, c_void_p, c_size_t], c_ssize_t,
	"""Reads bytes of the body of a request by pieces, and waits for them; http_request_body_stream () uses it.

	Args:
		http_request: The request, inside its handler and in its thread.
		buffer: Where the bytes are copied.
		size: The bytes that the buffer takes.

	Returns:
		The bytes that were read, 0 when the body ended, -1 on error with ctypes.get_errno ().
	"""
)

def http_request_body_stream (request: int, size: int = HTTP_REQUEST_BODY_PIECE_SIZE) -> Iterator[bytes]:
	"""Reads the body of a request by pieces while it arrives, inside its handler.

	The endpoint needs body_streaming=True, and its max body size is the limit of what is read. The request of another
	endpoint, that keeps its body whole, gives it as one piece, and one without a body gives none.

	Example:
		for piece in http_request_body_stream (request):
			digest.update (piece)

	Args:
		request: The request.
		size: The most bytes of each piece that is read.

	Yields:
		The pieces, until the body ends.

	Raises:
		OSError: With the errno of cerver: EFBIG for a body over the limit, EBADMSG for one that is not valid,
			ENOMEM without memory to receive it, ECANCELED when the cerver stops. TimeoutError when no bytes arrived in
			time, and ConnectionResetError when the client left.
	"""
	if (not http_request_body_is_streaming (request)):
		body = string_bytes (http_request_get_body (request))
		if (body):
			yield body

		return

	buffer = create_string_buffer (size)

	while (received := http_request_body_read (request, buffer, size)) > 0:
		yield buffer[:received]

	if (received < 0):
		error = get_errno ()
		raise OSError (error, os.strerror (error))
