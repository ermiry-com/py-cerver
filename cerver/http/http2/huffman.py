"""The Huffman code of HPACK (cerver/http/http2/huffman.h, RFC 7541 section 5.2 and Appendix B): the strings of the
header fields of HTTP/2.
"""

from ctypes import POINTER
from ctypes import c_void_p, c_char_p, c_int, c_size_t, c_uint, c_uint32
from ctypes import byref, create_string_buffer
from typing import TypeAlias

from ...lib import lib_function

__all__ = [
	"HTTP2_HUFFMAN_SYMBOLS", "HTTP2_HUFFMAN_END_OF_STRING", "HTTP2_HUFFMAN_CODE_MAX_BITS",
	"HTTP2_HUFFMAN_CODE_MIN_BITS",
	"Http2HuffmanError",
	"HTTP2_HUFFMAN_ERROR_NONE", "HTTP2_HUFFMAN_ERROR_END_OF_STRING", "HTTP2_HUFFMAN_ERROR_PADDING",
	"HTTP2_HUFFMAN_ERROR_PADDING_SIZE", "HTTP2_HUFFMAN_ERROR_OUTPUT",
	"http2_huffman_error_to_string", "http2_huffman_error_description",
	"http2_huffman_symbol_code", "http2_huffman_symbol_bits",
	"http2_huffman_encoded_size", "http2_huffman_encode", "http2_huffman_decode",
	"huffman_encode", "huffman_decode"
]

# the symbols of the code: the 256 values of a byte and the end of string (EOS)
HTTP2_HUFFMAN_SYMBOLS = 257

# the symbol of the end of string, that a string never has encoded
HTTP2_HUFFMAN_END_OF_STRING = 256

# the most and the least bits of the code of a symbol
HTTP2_HUFFMAN_CODE_MAX_BITS = 30
HTTP2_HUFFMAN_CODE_MIN_BITS = 5

# the bits of a byte, a decoded string is never longer than (length * 8) / HTTP2_HUFFMAN_CODE_MIN_BITS bytes
HUFFMAN_BYTE_BITS = 8

# the error of a string that is decoded, a row of HTTP2_HUFFMAN_ERROR_MAP
Http2HuffmanError: TypeAlias = c_int # type: ignore

HTTP2_HUFFMAN_ERROR_NONE = 0
HTTP2_HUFFMAN_ERROR_END_OF_STRING = 1
HTTP2_HUFFMAN_ERROR_PADDING = 2
HTTP2_HUFFMAN_ERROR_PADDING_SIZE = 3
HTTP2_HUFFMAN_ERROR_OUTPUT = 4

http2_huffman_error_to_string = lib_function (
	"http2_huffman_error_to_string", [Http2HuffmanError], c_char_p,
	"""Returns the name of a Huffman error, as bytes, b"Undefined" for a value out of the table."""
)

http2_huffman_error_description = lib_function (
	"http2_huffman_error_description", [Http2HuffmanError], c_char_p,
	"""Returns the description of a Huffman error, as bytes, b"Undefined" for a value out of the table."""
)

http2_huffman_symbol_code = lib_function (
	"http2_huffman_symbol_code", [c_uint], c_uint32,
	"""Returns the code of a symbol (a byte, or HTTP2_HUFFMAN_END_OF_STRING) in its least significant bits, 0 for
	a value that is not a symbol."""
)

http2_huffman_symbol_bits = lib_function (
	"http2_huffman_symbol_bits", [c_uint], c_uint,
	"""Returns the bits of the code of a symbol, from HTTP2_HUFFMAN_CODE_MIN_BITS to HTTP2_HUFFMAN_CODE_MAX_BITS, 0
	for a value that is not a symbol."""
)

http2_huffman_encoded_size = lib_function (
	"http2_huffman_encoded_size", [c_char_p, c_size_t], c_size_t,
	"""Returns the bytes that a string takes when it is encoded, with its padding; 0 for an empty string."""
)

http2_huffman_encode = lib_function (
	"http2_huffman_encode", [c_char_p, c_size_t, c_void_p, c_size_t], c_size_t,
	"""Encodes a string, its last byte padded with the most significant bits of the end of string.

	Args:
		data: The bytes of the string, None when the length is 0.
		length: The number of bytes.
		output: A buffer that can be written (create_string_buffer ()).
		size: The bytes of the output.

	Returns:
		The bytes that were written, http2_huffman_encoded_size (); 0 for an empty string and when the output is
		too small, that is left untouched.
	"""
)

http2_huffman_decode = lib_function (
	"http2_huffman_decode", [c_char_p, c_size_t, c_void_p, c_size_t, POINTER (c_size_t)], Http2HuffmanError,
	"""Decodes a string.

	A string with the symbol of the end of string, with a padding longer than 7 bits or with a padding that is not
	made of ones is an error (RFC 7541 section 5.2).

	Args:
		data: The bytes of the encoded string, None when the length is 0.
		length: The number of bytes.
		output: A buffer that can be written, None to only count.
		size: The bytes of the output, ignored without one.
		decoded: A c_size_t that gets the bytes of the decoded string (the ones before an error), or None.

	Returns:
		HTTP2_HUFFMAN_ERROR_NONE when the whole string was decoded, its error otherwise.
	"""
)

def huffman_encode (data: bytes) -> bytes:
	"""Returns the Huffman code of a string, with http2_huffman_encode (); empty for an empty string."""
	size = http2_huffman_encoded_size (data, len (data))
	output = create_string_buffer (size)

	written = http2_huffman_encode (data, len (data), output, size)

	return output.raw[:written]

def huffman_decode (data: bytes) -> bytes | None:
	"""Returns the string of a Huffman code, with http2_huffman_decode ().

	Args:
		data: The encoded bytes.

	Returns:
		The decoded bytes, None when the code is not valid.
	"""
	result = None

	size = (len (data) * HUFFMAN_BYTE_BITS) // HTTP2_HUFFMAN_CODE_MIN_BITS
	output = create_string_buffer (size)
	decoded = c_size_t (0)

	if (http2_huffman_decode (data, len (data), output, size, byref (decoded)) == HTTP2_HUFFMAN_ERROR_NONE):
		result = output.raw[:decoded.value]

	return result
