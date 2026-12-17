"""The frames of HTTP/2 (cerver/http/http2/frame.h, RFC 9113 sections 4 and 6): their types, their flags, the error
codes, the settings, and the readers and the writers of their headers and their payloads.

The parser of the frames of a connection (http2_frame_parser_*) is not bound: cerver runs it in the connections of
HTTP/2 of a cerver.
"""

from ctypes import POINTER, Structure
from ctypes import c_void_p, c_char_p, c_int, c_bool, c_size_t, c_uint, c_uint8, c_uint16, c_uint32
from ctypes import byref, create_string_buffer
from typing import TypeAlias

from ...lib import lib_function

__all__ = [
	"HTTP2_FRAME_HEADER_SIZE", "HTTP2_FRAME_DEFAULT_MAX_SIZE", "HTTP2_FRAME_MAX_SIZE", "HTTP2_STREAM_ID_MAX",
	"HTTP2_FRAME_PING_SIZE", "HTTP2_FRAME_SETTING_SIZE", "HTTP2_FRAME_WORD_SIZE", "HTTP2_FRAME_PRIORITY_SIZE",
	"HTTP2_FRAME_GOAWAY_MIN_SIZE", "HTTP2_CLIENT_PREFACE", "HTTP2_CLIENT_PREFACE_SIZE",
	"Http2FrameType",
	"HTTP2_FRAME_TYPE_DATA", "HTTP2_FRAME_TYPE_HEADERS", "HTTP2_FRAME_TYPE_PRIORITY", "HTTP2_FRAME_TYPE_RST_STREAM",
	"HTTP2_FRAME_TYPE_SETTINGS", "HTTP2_FRAME_TYPE_PUSH_PROMISE", "HTTP2_FRAME_TYPE_PING", "HTTP2_FRAME_TYPE_GOAWAY",
	"HTTP2_FRAME_TYPE_WINDOW_UPDATE", "HTTP2_FRAME_TYPE_CONTINUATION", "HTTP2_FRAME_TYPE_PRIORITY_UPDATE",
	"HTTP2_FRAME_FLAG_END_STREAM", "HTTP2_FRAME_FLAG_ACK", "HTTP2_FRAME_FLAG_END_HEADERS",
	"HTTP2_FRAME_FLAG_PADDED", "HTTP2_FRAME_FLAG_PRIORITY",
	"Http2Error",
	"HTTP2_ERROR_NO_ERROR", "HTTP2_ERROR_PROTOCOL_ERROR", "HTTP2_ERROR_INTERNAL_ERROR",
	"HTTP2_ERROR_FLOW_CONTROL_ERROR", "HTTP2_ERROR_SETTINGS_TIMEOUT", "HTTP2_ERROR_STREAM_CLOSED",
	"HTTP2_ERROR_FRAME_SIZE_ERROR", "HTTP2_ERROR_REFUSED_STREAM", "HTTP2_ERROR_CANCEL",
	"HTTP2_ERROR_COMPRESSION_ERROR", "HTTP2_ERROR_CONNECT_ERROR", "HTTP2_ERROR_ENHANCE_YOUR_CALM",
	"HTTP2_ERROR_INADEQUATE_SECURITY", "HTTP2_ERROR_HTTP_1_1_REQUIRED",
	"Http2Setting",
	"HTTP2_SETTING_HEADER_TABLE_SIZE", "HTTP2_SETTING_ENABLE_PUSH", "HTTP2_SETTING_MAX_CONCURRENT_STREAMS",
	"HTTP2_SETTING_INITIAL_WINDOW_SIZE", "HTTP2_SETTING_MAX_FRAME_SIZE", "HTTP2_SETTING_MAX_HEADER_LIST_SIZE",
	"HTTP2_SETTING_ENABLE_CONNECT_PROTOCOL", "HTTP2_SETTING_NO_RFC7540_PRIORITIES",
	"Http2Frame", "Http2FramePointer",
	"http2_frame_type_to_string", "http2_frame_type_is_known",
	"http2_error_to_string", "http2_error_description", "http2_setting_to_string",
	"http2_frame_header_write", "http2_frame_header_read", "http2_frame_check", "http2_frame_error_is_of_stream",
	"http2_frame_data", "http2_frame_word_read", "http2_frame_word_write",
	"http2_frame_setting_read", "http2_frame_setting_write",
	"http2_frame_header", "http2_frame_header_parse"
]

# the bytes of the header of a frame (RFC 9113 section 4.1)
HTTP2_FRAME_HEADER_SIZE = 9

# the smallest value of SETTINGS_MAX_FRAME_SIZE, the largest payload before a setting changes it: 2^14
HTTP2_FRAME_DEFAULT_MAX_SIZE = 16384

# the largest value of SETTINGS_MAX_FRAME_SIZE: 2^24 - 1
HTTP2_FRAME_MAX_SIZE = 16777215

# the largest id of a stream, and the largest size of a flow control window
HTTP2_STREAM_ID_MAX = 0x7FFFFFFF

# the bytes of the payload of a PING frame
HTTP2_FRAME_PING_SIZE = 8

# the bytes of each setting of a SETTINGS frame: its identifier and its value
HTTP2_FRAME_SETTING_SIZE = 6

# the bytes of the payload of a RST_STREAM and of a WINDOW_UPDATE frame
HTTP2_FRAME_WORD_SIZE = 4

# the bytes of the priority of a PRIORITY frame and of a HEADERS frame with its flag
HTTP2_FRAME_PRIORITY_SIZE = 5

# the bytes of a GOAWAY frame before its debug data: the last stream and the error code
HTTP2_FRAME_GOAWAY_MIN_SIZE = 8

# the client connection preface (RFC 9113 section 3.4), the SETTINGS frame of the client follows it
HTTP2_CLIENT_PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
HTTP2_CLIENT_PREFACE_SIZE = 24

# the type of a frame, a row of HTTP2_FRAME_TYPE_MAP (RFC 9113 section 6, RFC 9218 section 7.1); the functions
# take it as a byte, like it is in a frame
Http2FrameType: TypeAlias = c_int # type: ignore

HTTP2_FRAME_TYPE_DATA = 0x00
HTTP2_FRAME_TYPE_HEADERS = 0x01
HTTP2_FRAME_TYPE_PRIORITY = 0x02
HTTP2_FRAME_TYPE_RST_STREAM = 0x03
HTTP2_FRAME_TYPE_SETTINGS = 0x04
HTTP2_FRAME_TYPE_PUSH_PROMISE = 0x05
HTTP2_FRAME_TYPE_PING = 0x06
HTTP2_FRAME_TYPE_GOAWAY = 0x07
HTTP2_FRAME_TYPE_WINDOW_UPDATE = 0x08
HTTP2_FRAME_TYPE_CONTINUATION = 0x09
HTTP2_FRAME_TYPE_PRIORITY_UPDATE = 0x10

# the flags of the frames, each type has its own: END_STREAM of DATA and HEADERS, ACK of SETTINGS and PING,
# END_HEADERS of HEADERS, PUSH_PROMISE and CONTINUATION, PADDED of DATA, HEADERS and PUSH_PROMISE, PRIORITY of HEADERS
HTTP2_FRAME_FLAG_END_STREAM = 0x01
HTTP2_FRAME_FLAG_ACK = 0x01
HTTP2_FRAME_FLAG_END_HEADERS = 0x04
HTTP2_FRAME_FLAG_PADDED = 0x08
HTTP2_FRAME_FLAG_PRIORITY = 0x20

# an error code, a row of HTTP2_ERROR_MAP (RFC 9113 section 7)
Http2Error: TypeAlias = c_int # type: ignore

HTTP2_ERROR_NO_ERROR = 0x0
HTTP2_ERROR_PROTOCOL_ERROR = 0x1
HTTP2_ERROR_INTERNAL_ERROR = 0x2
HTTP2_ERROR_FLOW_CONTROL_ERROR = 0x3
HTTP2_ERROR_SETTINGS_TIMEOUT = 0x4
HTTP2_ERROR_STREAM_CLOSED = 0x5
HTTP2_ERROR_FRAME_SIZE_ERROR = 0x6
HTTP2_ERROR_REFUSED_STREAM = 0x7
HTTP2_ERROR_CANCEL = 0x8
HTTP2_ERROR_COMPRESSION_ERROR = 0x9
HTTP2_ERROR_CONNECT_ERROR = 0xa
HTTP2_ERROR_ENHANCE_YOUR_CALM = 0xb
HTTP2_ERROR_INADEQUATE_SECURITY = 0xc
HTTP2_ERROR_HTTP_1_1_REQUIRED = 0xd

# the identifier of a setting, a row of HTTP2_SETTING_MAP (RFC 9113 section 6.5.2, RFC 8441 and RFC 9218)
Http2Setting: TypeAlias = c_int # type: ignore

HTTP2_SETTING_HEADER_TABLE_SIZE = 0x1
HTTP2_SETTING_ENABLE_PUSH = 0x2
HTTP2_SETTING_MAX_CONCURRENT_STREAMS = 0x3
HTTP2_SETTING_INITIAL_WINDOW_SIZE = 0x4
HTTP2_SETTING_MAX_FRAME_SIZE = 0x5
HTTP2_SETTING_MAX_HEADER_LIST_SIZE = 0x6
HTTP2_SETTING_ENABLE_CONNECT_PROTOCOL = 0x8
HTTP2_SETTING_NO_RFC7540_PRIORITIES = 0x9

class Http2Frame (Structure):
	"""The header of a frame, ``Http2Frame`` (RFC 9113 section 4.1).

	Attributes:
		length: The bytes of the payload.
		type: The type, an HTTP2_FRAME_TYPE_* value or the one of an extension.
		flags: The flags, their meaning depends on the type.
		stream_id: The id of the stream, 0 for a frame of the connection; its reserved bit is ignored.
	"""

	_fields_ = [
		("length", c_uint32),
		("type", c_uint8),
		("flags", c_uint8),
		("stream_id", c_uint32)
	]

Http2FramePointer: TypeAlias = POINTER (Http2Frame) # type: ignore

http2_frame_type_to_string = lib_function (
	"http2_frame_type_to_string", [c_uint8], c_char_p,
	"""Returns the name of the type of a frame, as bytes, b"Unknown" for a type of an extension."""
)

http2_frame_type_is_known = lib_function (
	"http2_frame_type_is_known", [c_uint8], c_bool,
	"""Returns True for a type of HTTP2_FRAME_TYPE_MAP; a frame of another type is ignored (RFC 9113 section 4.1)."""
)

http2_error_to_string = lib_function (
	"http2_error_to_string", [c_uint32], c_char_p,
	"""Returns the name of an error code, as bytes, b"Unknown" for another code (taken as INTERNAL_ERROR)."""
)

http2_error_description = lib_function (
	"http2_error_description", [c_uint32], c_char_p,
	"""Returns the description of an error code, as bytes, b"Unknown" for another code."""
)

http2_setting_to_string = lib_function (
	"http2_setting_to_string", [c_uint16], c_char_p,
	"""Returns the name of the identifier of a setting, as bytes, b"Unknown" for another one (it is ignored)."""
)

http2_frame_header_write = lib_function (
	"http2_frame_header_write", [c_void_p, Http2FramePointer], None,
	"""Writes the header of a frame.

	Args:
		output: A buffer that can be written (create_string_buffer ()) of HTTP2_FRAME_HEADER_SIZE bytes.
		frame: The Http2Frame; the bits of its length above HTTP2_FRAME_MAX_SIZE and of its stream id above
			HTTP2_STREAM_ID_MAX are not written.
	"""
)

http2_frame_header_read = lib_function (
	"http2_frame_header_read", [c_char_p, Http2FramePointer], None,
	"""Reads the header of a frame.

	Args:
		data: The HTTP2_FRAME_HEADER_SIZE bytes of the header.
		frame: The Http2Frame that is written, without the reserved bit of its stream id.
	"""
)

http2_frame_check = lib_function (
	"http2_frame_check", [Http2FramePointer, c_uint32], Http2Error,
	"""Checks the header of a frame against the sizes and the stream that its type must have (RFC 9113 section 6).

	A frame of an unknown type is never an error.

	Args:
		frame: The Http2Frame.
		max_size: The largest payload that the peer was told, its SETTINGS_MAX_FRAME_SIZE.

	Returns:
		HTTP2_ERROR_NO_ERROR for a frame that can be processed, HTTP2_ERROR_FRAME_SIZE_ERROR or
		HTTP2_ERROR_PROTOCOL_ERROR otherwise; http2_frame_error_is_of_stream () tells if it only ends its stream.
	"""
)

http2_frame_error_is_of_stream = lib_function (
	"http2_frame_error_is_of_stream", [Http2FramePointer], c_bool,
	"""Returns True when the error of http2_frame_check () only ends the stream of the frame: a PRIORITY frame of a
	stream, whose size is not valid."""
)

http2_frame_data = lib_function (
	"http2_frame_data", [Http2FramePointer, c_char_p, POINTER (c_void_p), POINTER (c_size_t)], c_bool,
	"""Finds the data of a DATA or HEADERS frame without its padding and its priority.

	Args:
		frame: The Http2Frame, that http2_frame_check () accepted.
		payload: Its whole payload, None for a frame without one.
		data: A c_void_p that gets the address of the data inside the payload, NULL for an empty one.
		length: A c_size_t that gets the bytes of the data.

	Returns:
		True when the data was found, also when it is empty; False when the padding is longer than the payload
		or the frame is too short for its flags (a PROTOCOL_ERROR of the connection), the outputs are not written.
	"""
)

http2_frame_word_read = lib_function (
	"http2_frame_word_read", [c_char_p], c_uint32,
	"""Returns the value of 32 bits of the first HTTP2_FRAME_WORD_SIZE bytes of a payload, in network order."""
)

http2_frame_word_write = lib_function (
	"http2_frame_word_write", [c_void_p, c_uint32], None,
	"""Writes a value of 32 bits in network order, in a buffer of HTTP2_FRAME_WORD_SIZE bytes that can be written."""
)

http2_frame_setting_read = lib_function (
	"http2_frame_setting_read", [c_char_p, c_uint, POINTER (c_uint16), POINTER (c_uint32)], None,
	"""Reads a setting of the payload of a SETTINGS frame.

	Args:
		payload: The payload of the frame.
		index: The position of the setting, from 0 to its length / HTTP2_FRAME_SETTING_SIZE - 1.
		setting: A c_uint16 that gets the identifier of the setting.
		value: A c_uint32 that gets its value.
	"""
)

http2_frame_setting_write = lib_function (
	"http2_frame_setting_write", [c_void_p, c_uint16, c_uint32], None,
	"""Writes a setting of a SETTINGS frame, in a buffer of HTTP2_FRAME_SETTING_SIZE bytes that can be written.

	Args:
		output: The buffer.
		setting: The identifier of the setting, an HTTP2_SETTING_* value.
		value: Its value.
	"""
)

def http2_frame_header (length: int, frame_type: int, flags: int, stream_id: int) -> bytes:
	"""Returns the HTTP2_FRAME_HEADER_SIZE bytes of the header of a frame, with http2_frame_header_write ().

	Args:
		length: The bytes of its payload.
		frame_type: Its type, an HTTP2_FRAME_TYPE_* value.
		flags: Its flags, HTTP2_FRAME_FLAG_* values.
		stream_id: The id of its stream, 0 for a frame of the connection.

	Returns:
		The bytes of the header.
	"""
	output = create_string_buffer (HTTP2_FRAME_HEADER_SIZE)
	http2_frame_header_write (output, Http2Frame (length, frame_type, flags, stream_id))

	return output.raw

def http2_frame_header_parse (data: bytes) -> Http2Frame | None:
	"""Reads the header of a frame from its bytes, with http2_frame_header_read ().

	Args:
		data: The bytes, from the start of the frame.

	Returns:
		The Http2Frame, None when the bytes are less than HTTP2_FRAME_HEADER_SIZE.
	"""
	result = None

	if (len (data) >= HTTP2_FRAME_HEADER_SIZE):
		result = Http2Frame ()
		http2_frame_header_read (data, byref (result))

	return result
