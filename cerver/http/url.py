"""The percent-encoding of urls, and the parts of an absolute url (cerver 2.1b-28)."""

from ctypes import POINTER, Structure
from ctypes import c_void_p, c_char, c_char_p, c_int, c_bool, c_size_t, c_uint8, c_uint16
from ctypes import byref, create_string_buffer
from typing import TypeAlias

from ..lib import lib_function, lib_c_string, lib_take_c_string

__all__ = [
	"http_url_encode_c_string", "http_url_decode_c_string", "http_url_decode_path",
	"http_url_encode", "http_url_decode",
	"HTTP_URL_HOST_SIZE", "HTTP_URL_TARGET_SIZE",
	"HttpUrlScheme",
	"HTTP_URL_SCHEME_NONE", "HTTP_URL_SCHEME_HTTP", "HTTP_URL_SCHEME_HTTPS",
	"HTTP_URL_SCHEME_WS", "HTTP_URL_SCHEME_WSS",
	"HttpUrl", "HttpUrlPointer",
	"http_url_scheme_to_string", "http_url_parse", "http_url_authority",
	"url_parse", "url_authority"
]

# the bytes of the host and of the target of a url, with their end
HTTP_URL_HOST_SIZE = 1 << 8
HTTP_URL_TARGET_SIZE = 1 << 11

# the brackets of an IPv6, and the colon and the digits of a port
URL_AUTHORITY_SIZE = HTTP_URL_HOST_SIZE + 8

# the scheme of a url, a row of HTTP_URL_SCHEME_MAP
HttpUrlScheme: TypeAlias = c_int # type: ignore

HTTP_URL_SCHEME_NONE = 0
HTTP_URL_SCHEME_HTTP = 1
HTTP_URL_SCHEME_HTTPS = 2
HTTP_URL_SCHEME_WS = 3
HTTP_URL_SCHEME_WSS = 4

class HttpUrl (Structure):
	"""The parts of an absolute url (HttpUrl): the host is without the brackets of an IPv6, the port is the one of the
	url or the one of its scheme, and the target is the path and the query."""

	_fields_ = [
		("scheme", HttpUrlScheme),
		("secure", c_bool),
		("host", c_char * HTTP_URL_HOST_SIZE),
		("ipv6", c_bool),
		("port", c_uint16),
		("has_port", c_bool),
		("target", c_char * HTTP_URL_TARGET_SIZE)
	]

HttpUrlPointer = POINTER (HttpUrl)

http_url_encode_c_string = lib_function (
	"http_url_encode", [c_char_p], c_void_p,
	"""Returns a url-encoded copy of a string in a new C string, use http_url_encode ().

	Args:
		str: The string, as bytes.

	Returns:
		The address of the copy that the caller frees, None on error.
	"""
)

http_url_decode_c_string = lib_function (
	"http_url_decode", [c_char_p], c_void_p,
	"""Returns a url-decoded copy of a string in a new C string, use http_url_decode ().

	Args:
		str: The string, as bytes.

	Returns:
		The address of the copy that the caller frees, None on error.
	"""
)

http_url_decode_path = lib_function (
	"http_url_decode_path", [c_void_p, c_char_p, c_size_t], c_size_t,
	"""Decodes the percent escapes of a path into a buffer, a '+' stays a '+'.

	Args:
		destination: A writable buffer of at least length + 1 bytes.
		source: The path, as bytes.
		length: The length of the path.

	Returns:
		The length of the decoded path.
	"""
)

def http_url_encode (value: bytes) -> bytes | None:
	"""Returns a url-encoded copy of a value.

	Args:
		value: The bytes to encode.

	Returns:
		The encoded bytes, None on error.
	"""
	return lib_take_c_string (http_url_encode_c_string (value))

def http_url_decode (value: bytes) -> bytes | None:
	"""Returns a url-decoded copy of a value.

	Args:
		value: The bytes to decode.

	Returns:
		The decoded bytes, None on error.
	"""
	return lib_take_c_string (http_url_decode_c_string (value))

http_url_scheme_to_string = lib_function (
	"http_url_scheme_to_string", [HttpUrlScheme], c_char_p,
	"""Returns the name of a scheme, as bytes, b"None" for a value out of the table."""
)

http_url_parse = lib_function (
	"http_url_parse", [HttpUrlPointer, c_char_p], c_uint8,
	"""Parses an absolute url, use url_parse ().

	Args:
		url: A pointer to the HttpUrl that gets the parts, it is not changed when the url is rejected.
		text: The url, as bytes.

	Returns:
		0 when the url was parsed, 1 when it is not valid.
	"""
)

http_url_authority = lib_function (
	"http_url_authority", [HttpUrlPointer, c_char_p, c_size_t], c_size_t,
	"""Writes the authority of a url into a buffer, use url_authority ().

	Args:
		url: A pointer to the HttpUrl.
		buffer: The buffer of create_string_buffer ().
		size: The bytes of the buffer.

	Returns:
		The length of the authority, 0 when it does not fit.
	"""
)

def url_parse (text: str | bytes) -> HttpUrl | None:
	"""Parses an absolute url: http://, https://, ws:// or wss://.

	Args:
		text: The url, without a fragment, user information, spaces nor control characters. Its path and its query have
			to fit in HTTP_URL_TARGET_SIZE, a query without a path with the / that goes before it.

	Returns:
		The HttpUrl, None when the url is not valid.
	"""
	url = HttpUrl ()
	c_text = lib_c_string (text)

	# a string of C ends in its first NUL, the rest of the url would be lost
	if (c_text and (b"\0" in c_text)):
		return None

	return None if (http_url_parse (byref (url), c_text)) else url

def url_authority (url: HttpUrl) -> bytes | None:
	"""Returns the authority of a url, for a Host header: its host, in brackets for an IPv6, and its port when it is
	not the one of its scheme.

	Args:
		url: The HttpUrl of url_parse ().

	Returns:
		The authority, None on error.
	"""
	buffer = create_string_buffer (URL_AUTHORITY_SIZE)

	return buffer.value if (http_url_authority (byref (url), buffer, URL_AUTHORITY_SIZE)) else None
