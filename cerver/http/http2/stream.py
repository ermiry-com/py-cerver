"""The streams of HTTP/2 (cerver/http/http2/stream.h, RFC 9113 section 5): their states, what each frame does to
them, and the flow control windows.
"""

from ctypes import POINTER
from ctypes import c_char_p, c_int, c_int64, c_uint32
from ctypes import byref
from typing import TypeAlias

from ...lib import lib_function

from .frame import Http2Error

__all__ = [
	"HTTP2_WINDOW_DEFAULT_SIZE", "HTTP2_WINDOW_MAX_SIZE",
	"Http2StreamState",
	"HTTP2_STREAM_STATE_IDLE", "HTTP2_STREAM_STATE_OPEN", "HTTP2_STREAM_STATE_HALF_CLOSED_LOCAL",
	"HTTP2_STREAM_STATE_HALF_CLOSED_REMOTE", "HTTP2_STREAM_STATE_CLOSED",
	"Http2StreamEvent",
	"HTTP2_STREAM_EVENT_RECEIVE_HEADERS", "HTTP2_STREAM_EVENT_RECEIVE_HEADERS_END",
	"HTTP2_STREAM_EVENT_RECEIVE_DATA", "HTTP2_STREAM_EVENT_RECEIVE_DATA_END", "HTTP2_STREAM_EVENT_RECEIVE_RESET",
	"HTTP2_STREAM_EVENT_SEND_HEADERS", "HTTP2_STREAM_EVENT_SEND_HEADERS_END",
	"HTTP2_STREAM_EVENT_SEND_DATA", "HTTP2_STREAM_EVENT_SEND_DATA_END", "HTTP2_STREAM_EVENT_SEND_RESET",
	"http2_stream_state_to_string", "http2_stream_event_to_string", "http2_stream_state_next",
	"http2_window_increase", "http2_window_consume", "http2_window_adjust",
	"http2_stream_next"
]

# the size of a flow control window before a setting or a WINDOW_UPDATE changes it (RFC 9113 section 6.9.2)
HTTP2_WINDOW_DEFAULT_SIZE = 65535

# the largest size of a flow control window (RFC 9113 section 6.9.1): 2^31 - 1
HTTP2_WINDOW_MAX_SIZE = 0x7FFFFFFF

# the state of a stream, a row of HTTP2_STREAM_STATE_MAP; cerver never pushes, so no stream is reserved
Http2StreamState: TypeAlias = c_int # type: ignore

HTTP2_STREAM_STATE_IDLE = 0
HTTP2_STREAM_STATE_OPEN = 1
HTTP2_STREAM_STATE_HALF_CLOSED_LOCAL = 2
HTTP2_STREAM_STATE_HALF_CLOSED_REMOTE = 3
HTTP2_STREAM_STATE_CLOSED = 4

# what changes the state of a stream, a row of HTTP2_STREAM_EVENT_MAP; an event that ends the stream is the one of
# a frame with END_STREAM
Http2StreamEvent: TypeAlias = c_int # type: ignore

HTTP2_STREAM_EVENT_RECEIVE_HEADERS = 0
HTTP2_STREAM_EVENT_RECEIVE_HEADERS_END = 1
HTTP2_STREAM_EVENT_RECEIVE_DATA = 2
HTTP2_STREAM_EVENT_RECEIVE_DATA_END = 3
HTTP2_STREAM_EVENT_RECEIVE_RESET = 4
HTTP2_STREAM_EVENT_SEND_HEADERS = 5
HTTP2_STREAM_EVENT_SEND_HEADERS_END = 6
HTTP2_STREAM_EVENT_SEND_DATA = 7
HTTP2_STREAM_EVENT_SEND_DATA_END = 8
HTTP2_STREAM_EVENT_SEND_RESET = 9

http2_stream_state_to_string = lib_function (
	"http2_stream_state_to_string", [Http2StreamState], c_char_p,
	"""Returns the name of the state of a stream, as bytes, b"Undefined" for a value out of the table."""
)

http2_stream_event_to_string = lib_function (
	"http2_stream_event_to_string", [Http2StreamEvent], c_char_p,
	"""Returns the name of an event of a stream, as bytes, b"Undefined" for a value out of the table."""
)

http2_stream_state_next = lib_function (
	"http2_stream_state_next", [Http2StreamState, Http2StreamEvent, POINTER (c_int)], Http2Error,
	"""Applies an event to the state of a stream (RFC 9113 section 5.1).

	A stream that is closed takes the reset of its peer, and the one that cerver sends, without an error.

	Args:
		state: The HTTP2_STREAM_STATE_* of the stream.
		event: The HTTP2_STREAM_EVENT_*.
		next: A c_int that gets the state after the event, the same one when the event is not valid.

	Returns:
		HTTP2_ERROR_NO_ERROR for an event that the state takes. For a frame that was received:
		HTTP2_ERROR_STREAM_CLOSED for headers or data after the peer ended the stream, and
		HTTP2_ERROR_PROTOCOL_ERROR for data or a reset in a stream that is idle. For a frame to send:
		HTTP2_ERROR_INTERNAL_ERROR when the state does not allow it.
	"""
)

http2_window_increase = lib_function (
	"http2_window_increase", [POINTER (c_int64), c_uint32], Http2Error,
	"""Adds the increment of a WINDOW_UPDATE frame to a window (a c_int64).

	Returns:
		HTTP2_ERROR_NO_ERROR when the window grew; HTTP2_ERROR_PROTOCOL_ERROR for an increment of 0 and
		HTTP2_ERROR_FLOW_CONTROL_ERROR when it would be above HTTP2_WINDOW_MAX_SIZE, the window is the same.
	"""
)

http2_window_consume = lib_function (
	"http2_window_consume", [POINTER (c_int64), c_uint32], Http2Error,
	"""Takes the bytes of the payload of a DATA frame, with its padding, from a window (a c_int64).

	Returns:
		HTTP2_ERROR_NO_ERROR when the window had the bytes (an empty frame takes nothing, also from a window that
		is negative); HTTP2_ERROR_FLOW_CONTROL_ERROR when the frame is larger, the window is the same.
	"""
)

http2_window_adjust = lib_function (
	"http2_window_adjust", [POINTER (c_int64), c_uint32, c_uint32], Http2Error,
	"""Changes a window of a stream (a c_int64) by the difference between the previous and the current values of
	SETTINGS_INITIAL_WINDOW_SIZE (RFC 9113 section 6.9.2).

	Returns:
		HTTP2_ERROR_NO_ERROR when the window changed, it can be negative; HTTP2_ERROR_FLOW_CONTROL_ERROR when it
		would be above HTTP2_WINDOW_MAX_SIZE, the window is the same.
	"""
)

def http2_stream_next (state: int, event: int) -> tuple:
	"""Applies an event to the state of a stream, with http2_stream_state_next ().

	Args:
		state: The HTTP2_STREAM_STATE_* of the stream.
		event: The HTTP2_STREAM_EVENT_*.

	Returns:
		(error, next): the HTTP2_ERROR_* of the event and the state after it.
	"""
	next_state = c_int (state)
	error = http2_stream_state_next (state, event, byref (next_state))

	return (error, next_state.value)
