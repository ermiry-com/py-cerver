"""An HTTP response: its status, its headers, its body, and how it is compiled and sent."""

import functools
import json
import re

from ctypes import POINTER, byref, c_void_p, c_bool, c_char_p, c_size_t, c_uint, c_uint8, string_at

from ...lib import LibOwnedPointer
from ...lib import lib_function, lib_function_held, lib_c_string

from ..content import ContentType, HTTP_CONTENT_TYPE_HTML, HTTP_CONTENT_TYPE_JSON
from ..headers import HttpHeaderType
from ..headers import HTTP_HEADER_CONNECTION, HTTP_HEADER_CONTENT_LENGTH, HTTP_HEADER_SERVER
from ..headers import HTTP_HEADER_TRANSFER_ENCODING
from ..headers import http_header_type_with_string
from ..status import HttpStatus
from ..utils import BytesRangePointer

__all__ = [
	"http_response_delete", "http_response_get", "http_response_return",
	"http_response_set_status", "http_response_set_header",
	"http_response_header_set", "http_response_header_add", "http_response_header_remove",
	"http_response_header_count", "http_response_header_get", "http_response_header_value",
	"http_response_header_set_with_name", "http_response_header_add_with_name",
	"http_response_header_remove_with_name", "http_response_header_count_with_name",
	"http_response_header_get_with_name", "http_response_header_value_with_name",
	"http_response_add_header",
	"http_response_fields", "http_response_fields_have", "http_response_fields_add",
	"http_response_add_custom_header_variadic", "http_response_add_custom_header_value",
	"http_response_add_content_type_header", "http_response_add_content_length_header",
	"http_response_add_json_headers", "http_response_add_content_range_header",
	"http_response_add_video_headers",
	"http_response_add_cors_header", "http_response_add_cors_header_from_origin",
	"http_response_add_whitelist_cors_header_from_cerver",
	"http_response_add_whitelist_cors_header", "http_response_add_whitelist_cors_header_from_origin",
	"http_response_add_whitelist_cors_header_from_request",
	"http_response_add_cors_allow_credentials_header", "http_response_add_cors_allow_methods_header",
	"http_response_set_priority",
	"http_response_set_data", "http_response_set_data_ref", "http_response_create",
	"http_response_compile_header", "http_response_compile", "http_response_print",
	"http_response_send", "http_response_send_split", "http_response_create_and_send",
	"http_send_response"
]

# the format that adds a header value as it is
HEADER_VALUE_FORMAT = b"%s"

TEXT_ENCODING = "utf-8"

# the headers that cerver sets, and the bytes that a header can not have
HEADERS_OF_CERVER = (
	HTTP_HEADER_CONNECTION, HTTP_HEADER_CONTENT_LENGTH, HTTP_HEADER_SERVER, HTTP_HEADER_TRANSFER_ENCODING
)
# HTTP_HEADER_NAME_MAX, the most bytes of the name of a header
HEADER_NAME_SIZE = 128
# the characters of a token (RFC 9110)
HEADER_NAME_PATTERN = re.compile (rb"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
HEADER_INVALID_BYTES = (b"\r", b"\n", b"\0")

# the names that are kept, a service has few of them
HEADER_NAMES = 256

# what a line of a header has besides its name and its value
HEADER_LINE_EXTRA = len (b": \r\n")

# the bytes of the headers that fit in any response: the least limit that an application can set
# (HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE), without 256 of them for a Content-Type that was already added
HEADERS_SURE_SIZE = (1 << 10) - 256

http_response_delete = lib_function (
	"http_response_delete", [c_void_p], None,
	"""Releases a response with all of its data.

	Args:
		response: The HttpResponse, it must not be used after this call.
	""",
	keeps_gil=True
)

http_response_get = lib_function (
	"http_response_get", [], c_void_p,
	"""Takes an empty response from the pool of responses.

	Returns:
		The HttpResponse, given back with http_response_return ().
	"""
)

http_response_return = lib_function (
	"http_response_return", [c_void_p], None,
	"""Gives a response back to the pool of responses.

	Args:
		response: The HttpResponse of http_response_get ().
	"""
)

http_response_set_status = lib_function (
	"http_response_set_status", [c_void_p, HttpStatus], None,
	"""Sets the status of a response.

	Args:
		response: The HttpResponse.
		status: An HTTP_STATUS_* value.
	"""
)

http_response_set_header = lib_function (
	"http_response_set_header", [c_void_p, LibOwnedPointer, c_size_t], None,
	"""Sets the header of a response as the bytes that are sent, replacing the previous one.

	The headers that were added to the response are not sent. The response owns it from now on and frees it: the bytes
	of Python are a ctypes.ArgumentError.

	Args:
		response: The HttpResponse.
		header: The address of the header, allocated with malloc ().
		header_len: Its length.
	"""
)

http_response_header_set = lib_function (
	"http_response_header_set", [c_void_p, HttpHeaderType, c_char_p], c_uint8,
	"""Sets a header of a response, it replaces the ones that it has with the same type.

	Args:
		response: The HttpResponse.
		type: An HTTP_HEADER_* value.
		value: The value, as bytes, without a CR, a LF or a NUL.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_header_add = lib_function (
	"http_response_header_add", [c_void_p, HttpHeaderType, c_char_p], c_uint8,
	"""Adds a header to a response after the ones that it has, so a header can be repeated, like Set-Cookie.

	The headers are sent in the order they were added.

	Args:
		response: The HttpResponse.
		type: An HTTP_HEADER_* value.
		value: The value, as bytes, without a CR, a LF or a NUL.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_header_remove = lib_function (
	"http_response_header_remove", [c_void_p, HttpHeaderType], c_uint,
	"""Removes the headers of a response with the type.

	Args:
		response: The HttpResponse.
		type: An HTTP_HEADER_* value.

	Returns:
		The number of headers that were removed.
	"""
)

http_response_header_count = lib_function (
	"http_response_header_count", [c_void_p, HttpHeaderType], c_uint,
	"""Returns the number of headers of a response with the type.

	Args:
		response: The HttpResponse.
		type: An HTTP_HEADER_* value.
	"""
)

http_response_header_get = lib_function (
	"http_response_header_get", [c_void_p, HttpHeaderType, c_uint, POINTER (c_size_t)], c_void_p,
	"""Gets the value of a header of a response, that does not end with a NUL.

	http_response_header_value () returns it as bytes.

	Args:
		response: The HttpResponse.
		type: An HTTP_HEADER_* value.
		position: The position between the headers with the type, 0 is the first one that was added.
		value_length: Where the length of the value is written.

	Returns:
		The address of the value, None if the response does not have the header.
	"""
)

def http_response_header_value (response: int, header_type: int, position: int = 0) -> bytes | None:
	"""Returns the value of a header of a response.

	Args:
		response: The HttpResponse.
		header_type: An HTTP_HEADER_* value.
		position: The position between the headers with the type, 0 is the first one that was added.

	Returns:
		The value, None if the response does not have the header.
	"""
	length = c_size_t (0)
	value = http_response_header_get (response, header_type, position, byref (length))

	return string_at (value, length.value) if (value) else None

http_response_header_set_with_name = lib_function (
	"http_response_header_set_with_name", [c_void_p, c_char_p, c_char_p], c_uint8,
	"""Sets a header of a response by its name, it replaces the ones that it has with the same name.

	The name can be the one of any header, it is compared without case.

	Args:
		response: The HttpResponse.
		name: The name, as bytes, like b"X-Trace".
		value: The value, as bytes, without a CR, a LF or a NUL.

	Returns:
		0 on success, 1 on error: a name or a value that is not valid, or one of the headers that only cerver sets
		(Connection, Content-Length and Transfer-Encoding).
	"""
)

http_response_header_add_with_name = lib_function (
	"http_response_header_add_with_name", [c_void_p, c_char_p, c_char_p], c_uint8,
	"""Adds a header to a response by its name, after the ones that it has.

	Args:
		response: The HttpResponse.
		name: The name, as bytes.
		value: The value, as bytes, without a CR, a LF or a NUL.

	Returns:
		0 on success, 1 on error: a name or a value that is not valid, or one of the headers that only cerver sets
		(Connection, Content-Length and Transfer-Encoding).
	"""
)

http_response_header_remove_with_name = lib_function (
	"http_response_header_remove_with_name", [c_void_p, c_char_p], c_uint,
	"""Removes the headers of a response with the name.

	Args:
		response: The HttpResponse.
		name: The name, as bytes.

	Returns:
		The number of headers that were removed.
	"""
)

http_response_header_count_with_name = lib_function (
	"http_response_header_count_with_name", [c_void_p, c_char_p], c_uint,
	"""Returns the number of headers of a response with the name.

	Args:
		response: The HttpResponse.
		name: The name, as bytes.
	"""
)

http_response_header_get_with_name = lib_function (
	"http_response_header_get_with_name", [c_void_p, c_char_p, c_uint, POINTER (c_size_t)], c_void_p,
	"""Gets the value of a header of a response by its name, that does not end with a NUL.

	http_response_header_value_with_name () returns it as bytes.

	Args:
		response: The HttpResponse.
		name: The name, as bytes.
		position: The position between the headers with the name, 0 is the first one that was added.
		value_length: Where the length of the value is written.

	Returns:
		The address of the value, None if the response does not have the header.
	"""
)

def http_response_header_value_with_name (response: int, name: str | bytes, position: int = 0) -> bytes | None:
	"""Returns the value of a header of a response by its name.

	Args:
		response: The HttpResponse.
		name: The name of the header.
		position: The position between the headers with the name, 0 is the first one that was added.

	Returns:
		The value, None if the response does not have the header.
	"""
	length = c_size_t (0)
	value = http_response_header_get_with_name (response, lib_c_string (name), position, byref (length))

	return string_at (value, length.value) if (value) else None

http_response_add_header = lib_function (
	"http_response_add_header", [c_void_p, HttpHeaderType, c_char_p], c_uint8,
	"""Sets a header of a response, like http_response_header_set ().

	Args:
		response: The HttpResponse.
		type: An HTTP_HEADER_* value.
		actual_header: The value, as bytes.

	Returns:
		0 on success, 1 on error.
	"""
)

def http_response_field_value (name: str | bytes, value: str | bytes | int) -> bytes:
	"""Returns the bytes of the value of a header.

	Raises:
		TypeError: If it is not text, bytes or an int.
		ValueError: If it has a line break or a NUL, that would end the header.
	"""
	if (not isinstance (value, (str, bytes, int))):
		raise TypeError (f"The header {name!r} has a {type (value).__name__}")

	result = lib_c_string (str (value) if (isinstance (value, int)) else value)
	if (any (invalid in result for invalid in HEADER_INVALID_BYTES)):
		raise ValueError (f"The header {name!r} has a line break or a NUL")

	return result

# it only waits for the log, when a header does not fit
http_response_header_add_held = lib_function_held (http_response_header_add_with_name)

@functools.lru_cache (maxsize=HEADER_NAMES)
def http_response_field_name (name: str | bytes) -> bytes:
	"""Returns the bytes of the name of a header, an error is not kept.

	Raises:
		ValueError: If it is not the name of a header, or if it is one that cerver sets.
	"""
	field = lib_c_string (name)

	if ((len (field) > HEADER_NAME_SIZE) or (not HEADER_NAME_PATTERN.fullmatch (field))):
		raise ValueError (f"{name!r} is not the name of a header")

	if (http_header_type_with_string (field) in HEADERS_OF_CERVER):
		raise ValueError (f"The header {name!r} is set by cerver")

	return field

def http_response_fields (headers: dict | None) -> list:
	"""Checks the headers of a response before it is created.

	Args:
		headers: The values by the name of their header, or None. A value is a str, bytes, an int, or a list of them
			to send the header once for each one, like Set-Cookie.

	Returns:
		The (name, value) of each header, both as bytes, for http_response_fields_add ().

	Raises:
		TypeError: If a value is of another type.
		ValueError: If a name is not the one of a header, if it is one that cerver sets, or if a value can not be sent.
	"""
	fields = []

	for name, value in (headers or {}).items ():
		field = http_response_field_name (name)
		values = value if (isinstance (value, (list, tuple))) else [value]
		fields += [(field, http_response_field_value (name, item)) for item in values]

	return fields

def http_response_fields_have (fields: list, name: bytes) -> bool:
	"""Returns if some of the headers of http_response_fields () has a name, without regard to its case."""
	return any (field.lower () == name.lower () for field, _ in fields)

def http_response_fields_add (response: int, fields: list, is_new: bool = False) -> None:
	"""Adds the headers of http_response_fields () to a response.

	Args:
		response: The HttpResponse.
		fields: The headers.
		is_new: True for a response that has at most a Content-Type: the first headers, that always fit in it, are added
			without releasing the GIL.

	Raises:
		ValueError: If they do not fit in the response: 16 KiB, or what http_cerver_set_max_response_headers_size () set.
			It has the name of the first one that does not; the ones before it were added.
	"""
	size = 0 if (is_new) else HEADERS_SURE_SIZE

	for field, value in fields:
		size += len (field) + len (value) + HEADER_LINE_EXTRA
		add = http_response_header_add_held if (size <= HEADERS_SURE_SIZE) else http_response_header_add_with_name

		if (add (response, field, value)):
			raise ValueError (f"The headers do not fit in the response, from {field.decode ('ascii')}")

http_response_add_custom_header_variadic = lib_function (
	"http_response_add_custom_header", None, c_uint8,
	"""Adds a header to a response with a printf format (variadic).

	Args:
		response: The HttpResponse, as c_void_p.
		type: An HTTP_HEADER_* value, as c_int.
		format: The format, as bytes, followed by its arguments.

	Returns:
		0 on success, 1 on error.
	"""
)

def http_response_add_custom_header_value (response: int, header_type: int, value: str | bytes) -> int:
	"""Adds a header to a response with its exact value.

	Args:
		response: The HttpResponse.
		header_type: An HTTP_HEADER_* value.
		value: The value of the header.

	Returns:
		0 on success, 1 on error.
	"""
	return http_response_add_custom_header_variadic (
		c_void_p (response), HttpHeaderType (header_type),
		c_char_p (HEADER_VALUE_FORMAT), c_char_p (lib_c_string (value))
	)

http_response_add_content_type_header = lib_function (
	"http_response_add_content_type_header", [c_void_p, ContentType], c_uint8,
	"""Adds a Content-Type header to a response.

	Args:
		response: The HttpResponse.
		type: An HTTP_CONTENT_TYPE_* value.

	Returns:
		0 on success, 1 on error.
	""",
	keeps_gil=True
)

http_response_add_content_length_header = lib_function (
	"http_response_add_content_length_header", [c_void_p, c_size_t], c_uint8,
	"""Adds a Content-Length header to a response.

	Args:
		response: The HttpResponse.
		length: The length of the body in bytes.

	Returns:
		0 on success, 1 on error.
	""",
	keeps_gil=True
)

http_response_add_json_headers = lib_function (
	"http_response_add_json_headers", [c_void_p, c_size_t], None,
	"""Adds the Content-Type application/json and the Content-Length headers to a response.

	Args:
		response: The HttpResponse.
		json_len: The length of the body in bytes.
	"""
)

http_response_add_content_range_header = lib_function (
	"http_response_add_content_range_header", [c_void_p, BytesRangePointer], c_uint8,
	"""Adds a Content-Range header to a response from a BytesRange.

	Args:
		response: The HttpResponse.
		bytes_range: The BytesRange.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_add_video_headers = lib_function (
	"http_response_add_video_headers", [c_void_p, ContentType, BytesRangePointer], None,
	"""Adds the headers of a part of a video to a response.

	Args:
		response: The HttpResponse.
		content_type: The HTTP_CONTENT_TYPE_* of the video.
		bytes_range: The BytesRange of the part.
	"""
)

http_response_add_cors_header = lib_function (
	"http_response_add_cors_header", [c_void_p, c_char_p], c_uint8,
	"""Adds an Access-Control-Allow-Origin header to a response.

	Args:
		response: The HttpResponse.
		origin: The origin, as bytes.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_add_cors_header_from_origin = lib_function (
	"http_response_add_cors_header_from_origin", [c_void_p, c_void_p], c_uint8,
	"""Works like http_response_add_cors_header () with an HttpOrigin.

	Args:
		response: The HttpResponse.
		origin: The HttpOrigin.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_add_whitelist_cors_header_from_cerver = lib_function (
	"http_response_add_whitelist_cors_header_from_cerver", [c_void_p, c_void_p, c_char_p], c_uint8,
	"""Adds an Access-Control-Allow-Origin header only if the domain is in the whitelist of an
	HTTP cerver, cerver 2.1b-29. The HTTP cerver must stay alive while it is called.

	Args:
		response: The HttpResponse.
		http_cerver: The HttpCerver whose whitelist is used, usually the one that sends the response.
		domain: The domain, as bytes.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_add_whitelist_cors_header = lib_function (
	"http_response_add_whitelist_cors_header", [c_void_p, c_char_p], c_uint8,
	"""Adds an Access-Control-Allow-Origin header only if the domain is in the whitelist.

	Deprecated since cerver 2.1b-29: it takes the whitelist of the first HTTP cerver that is alive,
	use http_response_add_whitelist_cors_header_from_cerver () or ..._from_request ().

	Args:
		response: The HttpResponse.
		domain: The domain, as bytes.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_add_whitelist_cors_header_from_origin = lib_function (
	"http_response_add_whitelist_cors_header_from_origin", [c_void_p, c_void_p], c_uint8,
	"""Works like http_response_add_whitelist_cors_header () with an HttpOrigin.

	Deprecated since cerver 2.1b-29, like http_response_add_whitelist_cors_header ().

	Args:
		response: The HttpResponse.
		origin: The HttpOrigin.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_add_whitelist_cors_header_from_request = lib_function (
	"http_response_add_whitelist_cors_header_from_request", [c_void_p, c_void_p], c_uint8,
	"""Adds an Access-Control-Allow-Origin header if the Origin of the request is in the whitelist.

	Args:
		http_receive: The HttpReceive of the request.
		response: The HttpResponse.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_add_cors_allow_credentials_header = lib_function (
	"http_response_add_cors_allow_credentials_header", [c_void_p], c_uint8,
	"""Adds Access-Control-Allow-Credentials, needed when a CORS request has an Authorization.

	Args:
		response: The HttpResponse.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_add_cors_allow_methods_header = lib_function (
	"http_response_add_cors_allow_methods_header", [c_void_p, c_char_p], c_uint8,
	"""Adds Access-Control-Allow-Methods, needed in the responses to a preflight OPTIONS.

	Args:
		response: The HttpResponse.
		methods: The methods, as bytes, like b"GET, HEAD, OPTIONS".

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_set_priority = lib_function (
	"http_response_set_priority", [c_void_p, c_uint8, c_bool], c_uint8,
	"""Sets the priority of a response with its priority header (RFC 9218, cerver 2.1b-33).

	In a connection of HTTP/2 it is used instead of the one of its endpoint and the one that the client asked for. A
	proxy in front of the cerver can also use it. A response with http_response_set_header () does not send it.

	Args:
		response: The HttpResponse.
		urgency: The urgency, from 0, the most urgent one, to 7.
		incremental: True when the client uses the response as it arrives, like a video or an image.

	Returns:
		0 on success, 1 for a NULL response or an urgency out of its range.
	"""
)

http_response_set_data = lib_function (
	"http_response_set_data", [c_void_p, LibOwnedPointer, c_size_t], None,
	"""Sets the body of a response, that owns it from now on and frees it, replacing the previous one.

	It is not copied: the bytes of Python, that the response can not free, are a ctypes.ArgumentError.
	http_response_set_data_ref () takes them, and http_response_create () copies them.

	Args:
		response: The HttpResponse.
		data: The address of the body, allocated with malloc (); None leaves the response without a body.
		data_len: Its length.
	"""
)

http_response_set_data_ref = lib_function (
	"http_response_set_data_ref", [c_void_p, c_void_p, c_size_t], c_uint8,
	"""Sets a reference to the body of a response, it is not copied nor released.

	Args:
		response: The HttpResponse.
		data: The body, kept alive by the caller until the response was sent.
		data_size: Its length.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_create = lib_function (
	"http_response_create", [HttpStatus, c_void_p, c_size_t], c_void_p,
	"""Creates a response with a status and a copy of its body.

	Args:
		status: An HTTP_STATUS_* value.
		data: The body, as bytes, or None.
		data_len: Its length.

	Returns:
		The HttpResponse, released with http_response_delete ().
	""",
	keeps_gil=True
)

http_response_compile_header = lib_function (
	"http_response_compile_header", [c_void_p], None,
	"""Compiles the status and the headers of a response into a single buffer.

	Args:
		response: The HttpResponse.
	"""
)

http_response_compile = lib_function (
	"http_response_compile", [c_void_p], c_uint8,
	"""Compiles the header and the body of a response, ready to be sent.

	Args:
		response: The HttpResponse.

	Returns:
		0 on success, 1 on error: a response whose header could not be allocated is not compiled with only its body.
	"""
)

http_response_print = lib_function (
	"http_response_print", [c_void_p], None,
	"""Prints a response.

	Args:
		response: The HttpResponse.
	"""
)

http_response_send = lib_function (
	"http_response_send", [c_void_p, c_void_p], c_uint8,
	"""Sends a compiled response to the connection of a request, the response is not released.

	Args:
		response: The HttpResponse.
		http_receive: The HttpReceive of the request.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_send_split = lib_function (
	"http_response_send_split", [c_void_p, c_void_p], c_uint8,
	"""Sends the compiled header and the body of a response without joining them.

	Args:
		response: The HttpResponse.
		http_receive: The HttpReceive of the request.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_create_and_send = lib_function (
	"http_response_create_and_send", [HttpStatus, c_void_p, c_size_t, c_void_p], c_uint8,
	"""Creates and sends a response with a status and a body.

	Args:
		status: An HTTP_STATUS_* value.
		data: The body, as bytes, or None.
		data_len: Its length.
		http_receive: The HttpReceive of the request.

	Returns:
		0 on success, 1 on error.
	"""
)

def http_send_response_body (body, content_type: int) -> tuple:
	"""Returns the bytes and the content type of a body of http_send_response ()."""
	actual_body = body
	actual_content_type = content_type

	if (isinstance (body, (dict, list))):
		actual_body = json.dumps (body).encode (TEXT_ENCODING)
		actual_content_type = HTTP_CONTENT_TYPE_JSON

	elif (body is None):
		actual_body = b""

	elif (isinstance (body, str)):
		actual_body = body.encode (TEXT_ENCODING)

	return (actual_body, actual_content_type)

def http_send_response (
	http_receive: int, status_code: int,
	body: dict | list | str | bytes | None = None, body_len: int | None = None,
	content_type: int = HTTP_CONTENT_TYPE_HTML
) -> int:
	"""Creates and sends a response with a body.

	A dict or a list is sent as JSON. The length is the one of the encoded bytes, so a
	text with accents is never truncated.

	Args:
		http_receive: The HttpReceive of the request.
		status_code: An HTTP_STATUS_* value.
		body: A dict or a list (JSON), a str (utf-8), bytes, or None for an empty body.
		body_len: The length of the bytes to send, all of them by default.
		content_type: The content type of a str or bytes body, HTML by default.

	Returns:
		0 on success, 1 on error.
	"""
	result = 1

	actual_body, actual_content_type = http_send_response_body (body, content_type)
	length = len (actual_body) if (body_len is None) else body_len

	response = http_response_create (status_code, actual_body, length)
	if (response):
		http_response_add_content_type_header (response, actual_content_type)
		http_response_add_content_length_header (response, length)

		if (not http_response_compile (response)):
			result = http_response_send (response, http_receive)

		http_response_delete (response)

	return result
