"""HPACK (cerver/http/http2/hpack.h, RFC 7541): the compression of the header fields of HTTP/2, with its static
table, its dynamic table, its integers and its string literals.

An encoder and a decoder are the ones of a connection: their blocks are encoded and decoded one by one, in the order
of the connection, never from two threads at the same time.
"""

from ctypes import CFUNCTYPE, POINTER, Structure
from ctypes import c_void_p, c_char_p, c_int, c_bool, c_size_t, c_uint, c_uint8, c_uint32
from ctypes import addressof, byref, create_string_buffer, string_at
from typing import Any, TypeAlias

from ...lib import lib_function

__all__ = [
	"HTTP2_HPACK_STATIC_ENTRIES", "HTTP2_HPACK_ENTRY_OVERHEAD", "HTTP2_HPACK_DEFAULT_TABLE_SIZE",
	"HTTP2_HPACK_MAX_TABLE_SIZE", "HTTP2_HPACK_INTEGER_MAX", "HTTP2_HPACK_INTEGER_MAX_SIZE",
	"Http2HpackError",
	"HTTP2_HPACK_ERROR_NONE", "HTTP2_HPACK_ERROR_TRUNCATED", "HTTP2_HPACK_ERROR_INTEGER", "HTTP2_HPACK_ERROR_INDEX",
	"HTTP2_HPACK_ERROR_HUFFMAN", "HTTP2_HPACK_ERROR_TABLE_SIZE", "HTTP2_HPACK_ERROR_TABLE_UPDATE",
	"HTTP2_HPACK_ERROR_UPDATE_MISSING", "HTTP2_HPACK_ERROR_MEMORY", "HTTP2_HPACK_ERROR_LIST_SIZE",
	"HTTP2_HPACK_ERROR_HANDLER",
	"Http2HpackField", "Http2HpackFieldPointer", "Http2HpackFieldHandler",
	"http2_hpack_error_to_string", "http2_hpack_error_description", "http2_hpack_error_keeps_table",
	"http2_hpack_integer_encode", "http2_hpack_integer_decode",
	"http2_hpack_static_name", "http2_hpack_static_value", "http2_hpack_field_size",
	"http2_hpack_decoder_create", "http2_hpack_decoder_delete", "http2_hpack_decoder_set_max_table_size",
	"http2_hpack_decoder_table_size", "http2_hpack_decoder_table_entries", "http2_hpack_decode",
	"http2_hpack_encoder_create", "http2_hpack_encoder_delete", "http2_hpack_encoder_set_peer_table_size",
	"http2_hpack_encoder_table_size", "http2_hpack_encoder_table_entries",
	"http2_hpack_encoder_begin", "http2_hpack_encoder_add", "http2_hpack_encoder_block",
	"http2_hpack_field", "hpack_encode", "hpack_decode"
]

# the entries of the static table (RFC 7541 Appendix A), their indexes go from 1
HTTP2_HPACK_STATIC_ENTRIES = 61

# the bytes that an entry adds to its name and its value in the size of a table (RFC 7541 section 4.1)
HTTP2_HPACK_ENTRY_OVERHEAD = 32

# the size of a dynamic table before any setting changes it (RFC 9113 section 6.5.2): 2^12
HTTP2_HPACK_DEFAULT_TABLE_SIZE = 4096

# the largest size of a dynamic table that cerver keeps, for the tables of the two directions: 2^16
HTTP2_HPACK_MAX_TABLE_SIZE = 65536

# the largest value of an integer of a header block that cerver takes
HTTP2_HPACK_INTEGER_MAX = 0xFFFFFFFF

# the most bytes of an integer that cerver writes: its prefix and the five bytes of 32 bits
HTTP2_HPACK_INTEGER_MAX_SIZE = 6

# the value of a handler of the fields that goes on with the block
HPACK_HANDLER_CONTINUE = 0

# the error of a header block, a row of HTTP2_HPACK_ERROR_MAP: every one but LIST_SIZE and HANDLER leaves the
# dynamic table of the decoder out of step with the one of its peer, and the connection must end
Http2HpackError: TypeAlias = c_int # type: ignore

HTTP2_HPACK_ERROR_NONE = 0
HTTP2_HPACK_ERROR_TRUNCATED = 1
HTTP2_HPACK_ERROR_INTEGER = 2
HTTP2_HPACK_ERROR_INDEX = 3
HTTP2_HPACK_ERROR_HUFFMAN = 4
HTTP2_HPACK_ERROR_TABLE_SIZE = 5
HTTP2_HPACK_ERROR_TABLE_UPDATE = 6
HTTP2_HPACK_ERROR_UPDATE_MISSING = 7
HTTP2_HPACK_ERROR_MEMORY = 8
HTTP2_HPACK_ERROR_LIST_SIZE = 9
HTTP2_HPACK_ERROR_HANDLER = 10

class Http2HpackField (Structure):
	"""A header field of a block, ``Http2HpackField``: the bytes of its name and of its value, that are not
	terminated.

	http2_hpack_field () makes one that keeps its bytes; name_bytes () and value_bytes () read the ones of a field
	that a decoder gives, that are only valid during the call of its handler.

	Attributes:
		name: The address of the name, in lower case in a block that is valid in HTTP/2.
		name_length: The length of the name.
		value: The address of the value.
		value_length: The length of the value.
		sensitive: The field must never be indexed (RFC 7541 section 6.2.3).
	"""

	_fields_ = [
		("name", c_void_p),
		("name_length", c_size_t),
		("value", c_void_p),
		("value_length", c_size_t),
		("sensitive", c_bool)
	]

	def name_bytes (self) -> bytes:
		"""Returns a copy of the bytes of the name."""
		return string_at (self.name, self.name_length) if (self.name) else b""

	def value_bytes (self) -> bytes:
		"""Returns a copy of the bytes of the value."""
		return string_at (self.value, self.value_length) if (self.value) else b""

Http2HpackFieldPointer: TypeAlias = POINTER (Http2HpackField) # type: ignore

# int (*) (void *data, const Http2HpackField *field), called for each field of a block that is decoded; any value
# but 0 stops the calls (the block is still decoded whole) and http2_hpack_decode () returns HTTP2_HPACK_ERROR_HANDLER
Http2HpackFieldHandler: TypeAlias = CFUNCTYPE (c_int, c_void_p, Http2HpackFieldPointer) # type: ignore

http2_hpack_error_to_string = lib_function (
	"http2_hpack_error_to_string", [Http2HpackError], c_char_p,
	"""Returns the name of an HPACK error, as bytes, b"Undefined" for a value out of the table."""
)

http2_hpack_error_description = lib_function (
	"http2_hpack_error_description", [Http2HpackError], c_char_p,
	"""Returns the description of an HPACK error, as bytes, b"Undefined" for a value out of the table."""
)

http2_hpack_error_keeps_table = lib_function (
	"http2_hpack_error_keeps_table", [Http2HpackError], c_bool,
	"""Returns True when an error leaves the dynamic table of a decoder as the one of its peer: NONE, LIST_SIZE and
	HANDLER, the block was decoded whole and only its stream fails."""
)

http2_hpack_integer_encode = lib_function (
	"http2_hpack_integer_encode", [c_uint32, c_uint, c_uint8, c_void_p], c_size_t,
	"""Writes an integer with a prefix (RFC 7541 section 5.1).

	Args:
		value: The value.
		prefix_bits: The bits of the prefix, from 1 to 8.
		first_bits: The bits of the first byte above the prefix, as they are in that byte.
		output: A buffer that can be written of HTTP2_HPACK_INTEGER_MAX_SIZE bytes at least.

	Returns:
		The bytes that were written, 0 for a prefix that is not from 1 to 8 bits.
	"""
)

http2_hpack_integer_decode = lib_function (
	"http2_hpack_integer_decode", [c_char_p, c_size_t, c_uint, POINTER (c_uint32), POINTER (c_size_t)], Http2HpackError,
	"""Reads an integer with a prefix.

	Args:
		data: The bytes, from the one with the prefix.
		size: The number of bytes.
		prefix_bits: The bits of the prefix, from 1 to 8.
		value: A c_uint32 that gets the value.
		read: A c_size_t that gets the bytes of the integer.

	Returns:
		HTTP2_HPACK_ERROR_NONE when it was read, HTTP2_HPACK_ERROR_TRUNCATED when the bytes end before it, and
		HTTP2_HPACK_ERROR_INTEGER for a value above HTTP2_HPACK_INTEGER_MAX, more bytes than 32 bits need, or a
		prefix that is not from 1 to 8 bits.
	"""
)

http2_hpack_static_name = lib_function (
	"http2_hpack_static_name", [c_uint, POINTER (c_size_t)], c_char_p,
	"""Returns the name of an entry of the static table, from 1 to HTTP2_HPACK_STATIC_ENTRIES, as bytes; None for
	another index. Its length is written in the c_size_t of the second argument, that can be None."""
)

http2_hpack_static_value = lib_function (
	"http2_hpack_static_value", [c_uint, POINTER (c_size_t)], c_char_p,
	"""Returns the value of an entry of the static table, from 1 to HTTP2_HPACK_STATIC_ENTRIES, as bytes (empty for
	an entry without one); None for another index. Its length is written in the c_size_t of the second argument,
	that can be None."""
)

http2_hpack_field_size = lib_function (
	"http2_hpack_field_size", [c_size_t, c_size_t], c_size_t,
	"""Returns the size of a field in a header list and in a table: the lengths of its name and of its value, and
	HTTP2_HPACK_ENTRY_OVERHEAD."""
)

http2_hpack_decoder_create = lib_function (
	"http2_hpack_decoder_create", [c_size_t], c_void_p,
	"""Creates the decoder of a connection, with an empty dynamic table of HTTP2_HPACK_DEFAULT_TABLE_SIZE.

	Args:
		max_table_size: The largest limit that http2_hpack_decoder_set_max_table_size () will take; one above
			HTTP2_HPACK_MAX_TABLE_SIZE is taken as that one, and one below HTTP2_HPACK_DEFAULT_TABLE_SIZE as the
			default.

	Returns:
		The decoder, deleted with http2_hpack_decoder_delete (); None without memory.
	"""
)

http2_hpack_decoder_delete = lib_function (
	"http2_hpack_decoder_delete", [c_void_p], None,
	"""Deletes a decoder, None does nothing."""
)

http2_hpack_decoder_set_max_table_size = lib_function (
	"http2_hpack_decoder_set_max_table_size", [c_void_p, c_size_t], c_uint8,
	"""Sets the limit of the dynamic table that the peer acknowledged.

	A limit below the size that the table has now needs a table size update at the start of the next block, a
	block without it is HTTP2_HPACK_ERROR_UPDATE_MISSING.

	Returns:
		0 when the limit was set, 1 for a NULL decoder or a limit above the one of its creation.
	"""
)

http2_hpack_decoder_table_size = lib_function (
	"http2_hpack_decoder_table_size", [c_void_p], c_size_t,
	"""Returns the size of the dynamic table of a decoder, the sum of the sizes of its entries; 0 for NULL."""
)

http2_hpack_decoder_table_entries = lib_function (
	"http2_hpack_decoder_table_entries", [c_void_p], c_uint,
	"""Returns the entries of the dynamic table of a decoder; 0 for NULL."""
)

http2_hpack_decode = lib_function (
	"http2_hpack_decode", [c_void_p, c_char_p, c_size_t, c_size_t, Http2HpackFieldHandler, c_void_p], Http2HpackError,
	"""Decodes a whole header block: the fragments of its HEADERS and CONTINUATION frames together.

	A field after the limit of the list is not given to the handler, but the block is decoded to its end so the
	dynamic table follows the one of the peer.

	Args:
		decoder: The decoder of the connection.
		block: The bytes of the block.
		size: The number of bytes.
		max_list_size: The limit of the size of the header list, 0 for no limit.
		handler: An Http2HpackFieldHandler called for each field, an empty one to only update the table.
		data: Given to the handler.

	Returns:
		HTTP2_HPACK_ERROR_NONE when the block was decoded and every field was handled; with
		http2_hpack_error_keeps_table () the block was decoded whole; any other error ends the connection.
	"""
)

http2_hpack_encoder_create = lib_function (
	"http2_hpack_encoder_create", [c_size_t], c_void_p,
	"""Creates the encoder of a connection, with an empty dynamic table of HTTP2_HPACK_DEFAULT_TABLE_SIZE.

	Args:
		max_table_size: The largest dynamic table that it uses, whatever its peer allows; 0 never indexes a field,
			and one above HTTP2_HPACK_MAX_TABLE_SIZE is taken as that one.

	Returns:
		The encoder, deleted with http2_hpack_encoder_delete (); None without memory.
	"""
)

http2_hpack_encoder_delete = lib_function (
	"http2_hpack_encoder_delete", [c_void_p], None,
	"""Deletes an encoder, None does nothing."""
)

http2_hpack_encoder_set_peer_table_size = lib_function (
	"http2_hpack_encoder_set_peer_table_size", [c_void_p, c_size_t], None,
	"""Sets the limit of the dynamic table that the peer allows, its SETTINGS_HEADER_TABLE_SIZE: the table takes the
	smallest of it and the one of the creation, and the next block starts with its table size update."""
)

http2_hpack_encoder_table_size = lib_function (
	"http2_hpack_encoder_table_size", [c_void_p], c_size_t,
	"""Returns the size of the dynamic table of an encoder, the sum of the sizes of its entries; 0 for NULL."""
)

http2_hpack_encoder_table_entries = lib_function (
	"http2_hpack_encoder_table_entries", [c_void_p], c_uint,
	"""Returns the entries of the dynamic table of an encoder; 0 for NULL."""
)

http2_hpack_encoder_begin = lib_function (
	"http2_hpack_encoder_begin", [c_void_p], None,
	"""Starts a header block: the block of the encoder is emptied, and it starts with the table size updates that
	wait."""
)

http2_hpack_encoder_add = lib_function (
	"http2_hpack_encoder_add", [c_void_p, Http2HpackFieldPointer], c_uint8,
	"""Adds a field, whose name is in lower case, to the block of an encoder.

	A field of a table is written as its index, any other one as a literal that is added to the dynamic table; a
	sensitive one is never indexed, and a string is written with its Huffman code when it is shorter.

	Returns:
		0 when the field was added; 1 for a NULL argument, a string longer than HTTP2_HPACK_INTEGER_MAX, or a block
		that could not grow: the encoder must not be used for another block.
	"""
)

http2_hpack_encoder_block = lib_function (
	"http2_hpack_encoder_block", [c_void_p, POINTER (c_size_t)], c_void_p,
	"""Returns the address of the block of an encoder, what http2_hpack_encoder_add () wrote since
	http2_hpack_encoder_begin (), valid until the next call that changes the encoder; its bytes are written in the
	c_size_t of the second argument. None for a NULL encoder or an empty block."""
)

def http2_hpack_field (name: bytes | str, value: bytes | str, sensitive: bool = False) -> Http2HpackField:
	"""Returns a field that keeps copies of its name and its value.

	Args:
		name: The name, in lower case.
		value: The value.
		sensitive: True for a field that must never be indexed.

	Returns:
		The Http2HpackField.
	"""
	name_bytes = name.encode ("utf-8") if isinstance (name, str) else name
	value_bytes = value.encode ("utf-8") if isinstance (value, str) else value

	buffers = (create_string_buffer (name_bytes, len (name_bytes)), create_string_buffer (value_bytes, len (value_bytes)))

	field = Http2HpackField (
		addressof (buffers[0]), len (name_bytes), addressof (buffers[1]), len (value_bytes), sensitive
	)

	# the field points into its buffers
	field.buffers = buffers

	return field

def hpack_encode (encoder: Any, fields: list) -> bytes | None:
	"""Encodes a header block.

	Args:
		encoder: The encoder of http2_hpack_encoder_create ().
		fields: The fields, as (name, value) or (name, value, sensitive).

	Returns:
		The bytes of the block, None when a field could not be added.
	"""
	result = None

	http2_hpack_encoder_begin (encoder)

	added = all (http2_hpack_encoder_add (encoder, http2_hpack_field (*field)) == 0 for field in fields)
	if (added):
		size = c_size_t (0)
		block = http2_hpack_encoder_block (encoder, byref (size))
		result = string_at (block, size.value) if (block) else b""

	return result

def hpack_decode (decoder: Any, block: bytes, max_list_size: int = 0) -> tuple:
	"""Decodes a header block.

	Args:
		decoder: The decoder of http2_hpack_decoder_create ().
		block: The bytes of the block.
		max_list_size: The limit of the size of the header list, 0 for no limit.

	Returns:
		(error, fields): the HTTP2_HPACK_ERROR_* of the block and its fields as (name, value, sensitive), the ones
		that were decoded before an error.
	"""
	fields = []

	def on_field (data, field) -> int:
		fields.append ((field.contents.name_bytes (), field.contents.value_bytes (), field.contents.sensitive))

		return HPACK_HANDLER_CONTINUE

	# the handler only lives during the call
	handler = Http2HpackFieldHandler (on_field)

	error = http2_hpack_decode (decoder, block, len (block), max_list_size, handler, None)

	return (error, fields)
