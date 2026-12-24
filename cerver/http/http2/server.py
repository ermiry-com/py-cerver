"""How a cerver serves HTTP/2 (cerver/http/http2/http2.h, since cerver 2.1b-26): its settings and its stats.

A cerver serves HTTP/2 only after http_cerver_set_http2 (http_cerver, True), before it starts: with TLS it offers
h2 in its ALPN, and without TLS it takes the connections that start with the preface of HTTP/2 (prior knowledge).
The handlers are the same as the ones of HTTP/1.1, http_request_get_protocol_version () tells them apart.

The threads and, since cerver 2.1b-32, the event loops serve it; a cerver with CERVER_HANDLER_TYPE_POLL that serves
HTTP/2 does not start. The requests of a connection use at most a half of the threads of a pool, and at least one. In an
event loop a response waits in memory for its client: a send that returned does not mean that the client has it. Only
CERVER_HANDLER_TYPE_THREADS opens WebSockets over a stream, an event loop answers them with 501.

The responses of a connection leave in the order of their priorities (RFC 9218, since cerver 2.1b-33): the one of the
response, http_response_set_priority (), then the one of its endpoint, and then the one that the client asked for.

The body of a request is kept whole in memory before its handler runs, up to the max body size of its endpoint and
the max_buffered_size of the settings (a larger one is answered with 413), unless its endpoint reads it by pieces
(http_endpoint_set_body_streaming ()).
"""

from ctypes import POINTER, Structure
from ctypes import c_void_p, c_bool, c_size_t, c_uint, c_uint8, c_uint32, c_uint64
from typing import Any, TypeAlias

from ...lib import lib_function

__all__ = [
	"HTTP2_DEFAULT_MAX_CONCURRENT_STREAMS", "HTTP2_DEFAULT_MAX_HEADER_LIST_SIZE",
	"HTTP2_DEFAULT_SETTINGS_TIMEOUT", "HTTP2_DEFAULT_ABUSE_WINDOW", "HTTP2_DEFAULT_MAX_RESETS",
	"HTTP2_DEFAULT_MAX_CONTROL_FRAMES",
	"HTTP2_DEFAULT_MAX_BUFFERED_SIZE", "HTTP2_DEFAULT_MAX_STREAM_OUTPUT", "HTTP2_DEFAULT_MAX_OUTPUT",
	"HTTP2_DEFAULT_GOAWAY_TIMEOUT",
	"Http2Settings", "Http2SettingsPointer", "Http2Stats", "Http2StatsPointer",
	"http2_settings_init",
	"http_cerver_set_http2", "http_cerver_get_http2",
	"http_cerver_set_http2_settings", "http_cerver_get_http2_settings", "http_cerver_get_http2_stats",
	"http2_settings", "http2_stats"
]

# the streams that a client can have open at once in a connection: 2^7
HTTP2_DEFAULT_MAX_CONCURRENT_STREAMS = 128

# the largest decoded size of the fields of a request: 2^16
HTTP2_DEFAULT_MAX_HEADER_LIST_SIZE = 65536

# the seconds that a client has to acknowledge the settings: 2^3
HTTP2_DEFAULT_SETTINGS_TIMEOUT = 8

# the seconds of the window in which the frames of an attack are counted: 2^5
HTTP2_DEFAULT_ABUSE_WINDOW = 32

# the streams that a client can reset in a window (the rapid reset attack): 2^9
HTTP2_DEFAULT_MAX_RESETS = 512

# the control frames that a client can send in a window: PING, SETTINGS, PRIORITY, PRIORITY_UPDATE, the empty and
# unknown ones, and the WINDOW_UPDATE that no DATA explains: 2^11
HTTP2_DEFAULT_MAX_CONTROL_FRAMES = 2048

# the bytes of the requests that a connection keeps in memory: 2^25
HTTP2_DEFAULT_MAX_BUFFERED_SIZE = 33554432

# the bytes of a response that wait in its stream before its handler waits: 2^18
HTTP2_DEFAULT_MAX_STREAM_OUTPUT = 262144

# the bytes of all the responses that wait in a connection before their handlers wait: 2^20
HTTP2_DEFAULT_MAX_OUTPUT = 1048576

# the milliseconds between the two GOAWAY frames of a connection that ends: 2^10
HTTP2_DEFAULT_GOAWAY_TIMEOUT = 1024

class Http2Settings (Structure):
	"""How a cerver serves HTTP/2, ``Http2Settings``: what it tells its clients in its SETTINGS frame, and its limits.

	http2_settings_init () writes the defaults, and http_cerver_set_http2_settings () copies them.

	Attributes:
		max_concurrent_streams: SETTINGS_MAX_CONCURRENT_STREAMS, the streams that a client can have open at once.
		initial_window_size: SETTINGS_INITIAL_WINDOW_SIZE, the bytes of data that a client can send in a stream
			before an update.
		max_frame_size: SETTINGS_MAX_FRAME_SIZE, the largest payload of a frame that the cerver takes.
		header_table_size: SETTINGS_HEADER_TABLE_SIZE, the bytes of the dynamic table of HPACK of the requests.
		max_header_list_size: SETTINGS_MAX_HEADER_LIST_SIZE, the largest decoded size of the fields of a request.
		settings_timeout: The seconds that a client has to acknowledge the settings, 0 waits forever.
		abuse_window: The seconds of the window in which the frames of an attack are counted.
		max_resets: The streams that a client can reset in a window, one more ends its connection.
		max_control_frames: The control frames that a client can send in a window, one more ends its connection.
		max_buffered_size: The bytes of the requests that a connection keeps in memory before only the oldest one
			that is incomplete gets more window, and the largest body that is kept for its handler; 0 for no limit
			(cerver 2.1b-32).
		max_stream_output: The bytes of a response that wait in its stream for its client before its handler waits,
			only in the event loops (cerver 2.1b-32).
		max_output: The bytes of all the responses that wait in a connection before their handlers wait, only in the
			event loops (cerver 2.1b-32); the ones of the less urgent responses do not count for a more urgent one, up
			to twice this size (cerver 2.1b-33).
		goaway_timeout: The most milliseconds that a connection that ends without an error still takes streams after
			its first GOAWAY, less when its client answers the PING that follows it; 0 sends only the last GOAWAY,
			like a cerver that drains with CERVER_DRAIN_POLICY_REJECT (cerver 2.1b-33).
	"""

	_fields_ = [
		("max_concurrent_streams", c_uint32),
		("initial_window_size", c_uint32),
		("max_frame_size", c_uint32),
		("header_table_size", c_uint32),
		("max_header_list_size", c_uint32),
		("settings_timeout", c_uint),
		("abuse_window", c_uint),
		("max_resets", c_uint),
		("max_control_frames", c_uint),
		("max_buffered_size", c_size_t),
		("max_stream_output", c_size_t),
		("max_output", c_size_t),
		("goaway_timeout", c_uint)
	]

Http2SettingsPointer: TypeAlias = POINTER (Http2Settings) # type: ignore

class Http2Stats (Structure):
	"""The stats of HTTP/2 of a cerver, ``Http2Stats``, a copy that http_cerver_get_http2_stats () writes.

	Attributes:
		n_connections: The connections of HTTP/2 that started.
		n_active_connections: The connections of HTTP/2 that are open.
		n_streams: The streams whose request was given to a handler.
		n_refused_streams: The streams that were refused: over the limit, or while the connection ends.
		n_reset_streams: The streams that their client reset.
		n_stream_errors: The streams that the cerver reset with an error.
		n_connection_errors: The connections that the cerver ended with an error.
		n_abuse_connections: The connections that the cerver ended because of the frames of an attack.
	"""

	_fields_ = [
		("n_connections", c_uint64),
		("n_active_connections", c_uint64),
		("n_streams", c_uint64),
		("n_refused_streams", c_uint64),
		("n_reset_streams", c_uint64),
		("n_stream_errors", c_uint64),
		("n_connection_errors", c_uint64),
		("n_abuse_connections", c_uint64)
	]

Http2StatsPointer: TypeAlias = POINTER (Http2Stats) # type: ignore

http2_settings_init = lib_function (
	"http2_settings_init", [Http2SettingsPointer], None,
	"""Writes the default values of the settings of HTTP/2.

	Args:
		settings: The Http2Settings, None does nothing.
	"""
)

http_cerver_set_http2 = lib_function (
	"http_cerver_set_http2", [c_void_p, c_bool], c_uint8,
	"""Makes a cerver serve HTTP/2, or stop serving it; it is called before the cerver starts.

	With TLS the cerver adds h2 to its ALPN, before http/1.1; without TLS it takes the connections that start
	with the preface of HTTP/2. A cerver with CERVER_HANDLER_TYPE_POLL that serves HTTP/2 does not start, and
	neither does one whose own ALPN has h2 without this call.

	Args:
		http_cerver: The HttpCerver.
		enable: True to serve HTTP/2, False to stop serving it (its settings are released).

	Returns:
		0 on success, 1 for a NULL HttpCerver or without memory for its settings.
	"""
)

http_cerver_get_http2 = lib_function (
	"http_cerver_get_http2", [c_void_p], c_bool,
	"""Returns whether a cerver serves HTTP/2.

	Args:
		http_cerver: The HttpCerver.

	Returns:
		True after http_cerver_set_http2 () with True, False for a NULL HttpCerver.
	"""
)

http_cerver_set_http2_settings = lib_function (
	"http_cerver_set_http2_settings", [c_void_p, Http2SettingsPointer], c_uint8,
	"""Sets the settings of HTTP/2 of a cerver that serves it; it is called before the cerver starts.

	Args:
		http_cerver: The HttpCerver, after http_cerver_set_http2 ().
		settings: The Http2Settings, copied.

	Returns:
		0 on success, 1 for a NULL argument, a cerver that does not serve HTTP/2, or a value out of its range:
		a window above 2^31 - 1, a frame size out of 2^14 to 2^24 - 1, a header table above
		HTTP2_HPACK_MAX_TABLE_SIZE, no streams, no abuse window, no max_stream_output or no max_output.
	"""
)

http_cerver_get_http2_settings = lib_function (
	"http_cerver_get_http2_settings", [c_void_p], Http2SettingsPointer,
	"""Returns the settings of HTTP/2 of a cerver.

	Args:
		http_cerver: The HttpCerver.

	Returns:
		A pointer to its Http2Settings, owned by the cerver; a NULL pointer (False) when it does not serve HTTP/2.
		http2_settings () returns a copy.
	"""
)

http_cerver_get_http2_stats = lib_function (
	"http_cerver_get_http2_stats", [c_void_p, Http2StatsPointer], None,
	"""Copies the stats of HTTP/2 of a cerver, read with atomics.

	Args:
		http_cerver: The HttpCerver.
		stats: The Http2Stats that is written, all 0 for a cerver that does not serve HTTP/2.
	"""
)

def http2_settings (http_cerver: Any = None) -> Http2Settings | None:
	"""Returns a copy of the settings of HTTP/2 of a cerver, or the default ones.

	Args:
		http_cerver: The HttpCerver, None for the defaults of http2_settings_init ().

	Returns:
		The Http2Settings, None when the cerver does not serve HTTP/2.
	"""
	result = None

	if (http_cerver is None):
		result = Http2Settings ()
		http2_settings_init (result)

	else:
		settings = http_cerver_get_http2_settings (http_cerver)
		if (settings):
			result = Http2Settings.from_buffer_copy (settings.contents)

	return result

def http2_stats (http_cerver: Any) -> Http2Stats:
	"""Returns the stats of HTTP/2 of a cerver.

	Args:
		http_cerver: The HttpCerver.

	Returns:
		A copy of its Http2Stats, all 0 when it does not serve HTTP/2.
	"""
	stats = Http2Stats ()
	http_cerver_get_http2_stats (http_cerver, stats)

	return stats
