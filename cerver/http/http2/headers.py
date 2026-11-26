"""The header fields of the messages of HTTP/2 (cerver/http/http2/headers.h, RFC 9113 section 8): what makes the
fields of a request valid.

The encoders of the head and the trailers of a response (http2_response_head_encode () and
http2_response_trailers_encode ()) are not bound: they take the HttpHeaders of a response, a struct that the
package does not mirror, and cerver runs them for the responses of its streams.
"""

from ctypes import POINTER, Structure
from ctypes import c_char_p, c_int, c_bool, c_uint, c_uint64
from typing import TypeAlias

from ...lib import lib_function

from .hpack import Http2HpackFieldPointer

__all__ = [
	"Http2FieldsError",
	"HTTP2_FIELDS_ERROR_NONE", "HTTP2_FIELDS_ERROR_NAME", "HTTP2_FIELDS_ERROR_VALUE",
	"HTTP2_FIELDS_ERROR_PSEUDO_UNKNOWN", "HTTP2_FIELDS_ERROR_PSEUDO_REPEATED", "HTTP2_FIELDS_ERROR_PSEUDO_LATE",
	"HTTP2_FIELDS_ERROR_PSEUDO_MISSING", "HTTP2_FIELDS_ERROR_PSEUDO_FORBIDDEN", "HTTP2_FIELDS_ERROR_CONNECTION",
	"HTTP2_FIELDS_ERROR_TE", "HTTP2_FIELDS_ERROR_CONTENT_LENGTH",
	"Http2FieldKind",
	"HTTP2_FIELD_KIND_REGULAR", "HTTP2_FIELD_KIND_METHOD", "HTTP2_FIELD_KIND_SCHEME", "HTTP2_FIELD_KIND_AUTHORITY",
	"HTTP2_FIELD_KIND_PATH", "HTTP2_FIELD_KIND_PROTOCOL", "HTTP2_FIELD_KINDS",
	"Http2RequestFields", "Http2RequestFieldsPointer",
	"http2_fields_error_to_string", "http2_fields_error_description",
	"http2_request_fields_init", "http2_request_fields_check", "http2_request_fields_end",
	"http2_trailer_field_check"
]

# what makes the fields of a request malformed, a row of HTTP2_FIELDS_ERROR_MAP (RFC 9113 section 8.1.1): a
# PROTOCOL_ERROR of its stream
Http2FieldsError: TypeAlias = c_int # type: ignore

HTTP2_FIELDS_ERROR_NONE = 0
HTTP2_FIELDS_ERROR_NAME = 1
HTTP2_FIELDS_ERROR_VALUE = 2
HTTP2_FIELDS_ERROR_PSEUDO_UNKNOWN = 3
HTTP2_FIELDS_ERROR_PSEUDO_REPEATED = 4
HTTP2_FIELDS_ERROR_PSEUDO_LATE = 5
HTTP2_FIELDS_ERROR_PSEUDO_MISSING = 6
HTTP2_FIELDS_ERROR_PSEUDO_FORBIDDEN = 7
HTTP2_FIELDS_ERROR_CONNECTION = 8
HTTP2_FIELDS_ERROR_TE = 9
HTTP2_FIELDS_ERROR_CONTENT_LENGTH = 10

# what a field of a request is, a row of HTTP2_FIELD_KIND_MAP: the pseudo-headers of RFC 9113 section 8.3.1 and
# the :protocol of RFC 8441 section 4
Http2FieldKind: TypeAlias = c_int # type: ignore

HTTP2_FIELD_KIND_REGULAR = 0
HTTP2_FIELD_KIND_METHOD = 1
HTTP2_FIELD_KIND_SCHEME = 2
HTTP2_FIELD_KIND_AUTHORITY = 3
HTTP2_FIELD_KIND_PATH = 4
HTTP2_FIELD_KIND_PROTOCOL = 5

HTTP2_FIELD_KINDS = 6

class Http2RequestFields (Structure):
	"""What the fields of a request said so far, ``Http2RequestFields``, to check each one against the ones before
	it; http2_request_fields_init () starts it.

	Attributes:
		found: The pseudo-headers that were found, by their HTTP2_FIELD_KIND_*.
		regular: A regular field was found, a pseudo-header can not follow.
		connect: The method is CONNECT.
		has_content_length: The request has a content-length.
		content_length: The value of its content-length.
		count: The fields that were checked.
	"""

	_fields_ = [
		("found", c_bool * HTTP2_FIELD_KINDS),
		("regular", c_bool),
		("connect", c_bool),
		("has_content_length", c_bool),
		("content_length", c_uint64),
		("count", c_uint)
	]

Http2RequestFieldsPointer: TypeAlias = POINTER (Http2RequestFields) # type: ignore

http2_fields_error_to_string = lib_function (
	"http2_fields_error_to_string", [Http2FieldsError], c_char_p,
	"""Returns the name of an error of the fields of a request, as bytes, b"Undefined" for a value out of the table."""
)

http2_fields_error_description = lib_function (
	"http2_fields_error_description", [Http2FieldsError], c_char_p,
	"""Returns the description of an error of the fields of a request, as bytes, b"Undefined" for a value out of the
	table."""
)

http2_request_fields_init = lib_function (
	"http2_request_fields_init", [Http2RequestFieldsPointer], None,
	"""Starts the check of the fields of a request in an Http2RequestFields."""
)

http2_request_fields_check = lib_function (
	"http2_request_fields_check", [Http2RequestFieldsPointer, Http2HpackFieldPointer, POINTER (c_int)], Http2FieldsError,
	"""Checks the next field of a request, in the order of its header block (RFC 9113 sections 8.2 and 8.3).

	Its name in lower case and its value without the bytes that end a line of HTTP/1.1, the pseudo-headers of a
	request once each and before the regular fields, no field of a connection of HTTP/1.1, a te that is only
	trailers, and a content-length that is a number.

	Args:
		fields: The Http2RequestFields of the check.
		field: The Http2HpackField.
		kind: A c_int that gets its HTTP2_FIELD_KIND_*, or None.

	Returns:
		HTTP2_FIELDS_ERROR_NONE for a field that is valid, its error otherwise: the request is malformed.
	"""
)

http2_request_fields_end = lib_function (
	"http2_request_fields_end", [Http2RequestFieldsPointer, c_bool], Http2FieldsError,
	"""Ends the check of the fields of a request: the pseudo-headers that its method needs (RFC 9113 sections 8.3.1
	and 8.5, RFC 8441 section 4).

	Args:
		fields: The Http2RequestFields, after its last field.
		connect_protocol: The cerver sent SETTINGS_ENABLE_CONNECT_PROTOCOL.

	Returns:
		HTTP2_FIELDS_ERROR_NONE when the request has its pseudo-headers, HTTP2_FIELDS_ERROR_PSEUDO_MISSING when
		one that it needs is missing, HTTP2_FIELDS_ERROR_PSEUDO_FORBIDDEN when one that it can not have is present.
	"""
)

http2_trailer_field_check = lib_function (
	"http2_trailer_field_check", [Http2HpackFieldPointer], Http2FieldsError,
	"""Checks a field of the trailers of a request: a regular field, never a pseudo-header (RFC 9113 section 8.1),
	with the rules of http2_request_fields_check (); returns HTTP2_FIELDS_ERROR_NONE for a field that is valid."""
)
