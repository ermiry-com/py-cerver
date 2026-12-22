"""The bridge between a stream of HTTP/2 and the messages of HTTP/1.1 (cerver/http/http2/bridge.h): the request of a
stream written as a request of HTTP/1.1, that the handlers of cerver take.

The reader of a response (http2_response_reader_*) is not bound: its sink gets the HttpHeaders of the response, a
struct that the package does not mirror, and cerver runs it for the responses of its streams.
"""

from ctypes import POINTER
from ctypes import c_void_p, c_char_p, c_int, c_bool, c_size_t
from ctypes import byref, string_at
from typing import Any, TypeAlias

from ...lib import lib_function

from .headers import Http2FieldsError
from .hpack import Http2HpackFieldPointer

__all__ = [
	"Http2BridgeError",
	"HTTP2_BRIDGE_ERROR_NONE", "HTTP2_BRIDGE_ERROR_FIELDS", "HTTP2_BRIDGE_ERROR_TARGET", "HTTP2_BRIDGE_ERROR_SIZE",
	"HTTP2_BRIDGE_ERROR_LENGTH", "HTTP2_BRIDGE_ERROR_CONNECT", "HTTP2_BRIDGE_ERROR_MEMORY",
	"HTTP2_BRIDGE_ERROR_STATE", "HTTP2_BRIDGE_ERROR_RESPONSE", "HTTP2_BRIDGE_ERROR_SINK",
	"http2_bridge_error_to_string", "http2_bridge_error_description",
	"http2_request_writer_create", "http2_request_writer_delete", "http2_request_writer_field",
	"http2_request_writer_head_end", "http2_request_writer_data", "http2_request_writer_end",
	"http2_request_writer_fields_error", "http2_request_writer_is_head", "http2_request_writer_is_tunnel",
	"http2_request_writer_bytes", "http2_request_writer_text"
]

# an error of the bridge, a row of HTTP2_BRIDGE_ERROR_MAP
Http2BridgeError: TypeAlias = c_int # type: ignore

HTTP2_BRIDGE_ERROR_NONE = 0
HTTP2_BRIDGE_ERROR_FIELDS = 1
HTTP2_BRIDGE_ERROR_TARGET = 2
HTTP2_BRIDGE_ERROR_SIZE = 3
HTTP2_BRIDGE_ERROR_LENGTH = 4
HTTP2_BRIDGE_ERROR_CONNECT = 5
HTTP2_BRIDGE_ERROR_MEMORY = 6
HTTP2_BRIDGE_ERROR_STATE = 7
HTTP2_BRIDGE_ERROR_RESPONSE = 8
HTTP2_BRIDGE_ERROR_SINK = 9

http2_bridge_error_to_string = lib_function (
	"http2_bridge_error_to_string", [Http2BridgeError], c_char_p,
	"""Returns the name of an error of the bridge, as bytes, b"Undefined" for a value out of the table."""
)

http2_bridge_error_description = lib_function (
	"http2_bridge_error_description", [Http2BridgeError], c_char_p,
	"""Returns the description of an error of the bridge, as bytes, b"Undefined" for a value out of the table."""
)

http2_request_writer_create = lib_function (
	"http2_request_writer_create", [c_size_t], c_void_p,
	"""Creates the writer of the request of a stream, that writes it as the bytes of a request of HTTP/1.1.

	Its calls follow the stream: each field of its header block, the end of its head, each piece of its data, and
	its end.

	Args:
		max_head_size: The most bytes of the request line and the headers, 0 for no limit.

	Returns:
		The writer, deleted with http2_request_writer_delete (); None without memory.
	"""
)

http2_request_writer_delete = lib_function (
	"http2_request_writer_delete", [c_void_p], None,
	"""Deletes the writer of a request, None does nothing."""
)

http2_request_writer_field = lib_function (
	"http2_request_writer_field", [c_void_p, Http2HpackFieldPointer], Http2BridgeError,
	"""Takes the next field of the header block of the request, in its order.

	The field is checked with http2_request_fields_check (); the method must be a token, the path start with /
	(or *) with only visible ASCII bytes, and the authority have no spaces or control bytes. The cookie fields are
	joined in one header, and a host field is left out when the request has an :authority.

	Returns:
		HTTP2_BRIDGE_ERROR_NONE when it was taken; FIELDS for a malformed field
		(http2_request_writer_fields_error ()), TARGET, SIZE, MEMORY, or STATE after the end of the head.
	"""
)

http2_request_writer_head_end = lib_function (
	"http2_request_writer_head_end", [c_void_p, c_bool], Http2BridgeError,
	"""Ends the head of the request: its request line and its headers are written.

	A request with a content-length keeps it; one without it whose stream goes on is written with
	Transfer-Encoding: chunked, and its data as chunks. An extended CONNECT with :protocol websocket (RFC 8441)
	whose stream goes on is written as the GET of the upgrade to a WebSocket (since cerver 2.1b-28).

	Args:
		writer: The writer.
		end_stream: The header block ended its stream, the request has no data.

	Returns:
		HTTP2_BRIDGE_ERROR_NONE when the head was written; FIELDS for a pseudo-header that is missing or forbidden,
		CONNECT for a CONNECT request that is not the one of a WebSocket, LENGTH for a stream that ended with a
		content-length that is not 0, SIZE, MEMORY, or STATE after the end of the head.
	"""
)

http2_request_writer_data = lib_function (
	"http2_request_writer_data", [c_void_p, c_char_p, c_size_t], Http2BridgeError,
	"""Takes a piece of the data of the request.

	Returns:
		HTTP2_BRIDGE_ERROR_NONE when it was written; LENGTH for more data than its content-length, MEMORY, or STATE
		before the end of the head or after the end of the request.
	"""
)

http2_request_writer_end = lib_function (
	"http2_request_writer_end", [c_void_p], Http2BridgeError,
	"""Ends the request, its stream ended.

	Returns:
		HTTP2_BRIDGE_ERROR_NONE when the request is complete; LENGTH for less data than its content-length,
		MEMORY, or STATE before the end of the head.
	"""
)

http2_request_writer_fields_error = lib_function (
	"http2_request_writer_fields_error", [c_void_p], Http2FieldsError,
	"""Returns the HTTP2_FIELDS_ERROR_* that the writer found, HTTP2_FIELDS_ERROR_NONE without one."""
)

http2_request_writer_is_head = lib_function (
	"http2_request_writer_is_head", [c_void_p], c_bool,
	"""Returns True when the method of the request is HEAD, after the end of its head: its response has no data."""
)

http2_request_writer_is_tunnel = lib_function (
	"http2_request_writer_is_tunnel", [c_void_p], c_bool,
	"""Returns True when the request is the extended CONNECT of a WebSocket (RFC 8441), after the end of its head: the
	data of its stream are the frames of the WebSocket (since cerver 2.1b-28)."""
)

http2_request_writer_bytes = lib_function (
	"http2_request_writer_bytes", [c_void_p, POINTER (c_size_t)], c_void_p,
	"""Returns the address of the bytes of the request that were written so far (its head once it ended, and its
	data), valid until the next call that changes the writer; their number is written in the c_size_t of the second
	argument. None before the end of the head."""
)

def http2_request_writer_text (writer: Any) -> bytes | None:
	"""Returns a copy of the bytes of the request that a writer wrote so far.

	Args:
		writer: The writer of http2_request_writer_create ().

	Returns:
		The bytes, None before the end of its head.
	"""
	result = None

	length = c_size_t (0)
	written = http2_request_writer_bytes (writer, byref (length))
	if (written):
		result = string_at (written, length.value)

	return result
