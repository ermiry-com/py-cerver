"""Live events: the cerver tells its clients when something happens, with Server-Sent Events."""

from ctypes import POINTER, Structure, byref
from ctypes import c_void_p, c_char_p, c_int, c_uint, c_uint8, c_uint32, c_size_t
from typing import Any, Callable, TypeAlias

from ..lib import lib_c_string, lib_function

from .results import http_json_encode

__all__ = [
	"HTTP_EVENTS_DEFAULT_MAX_STREAMS", "HTTP_EVENTS_DEFAULT_MAX_QUEUE",
	"HTTP_EVENTS_DEFAULT_HEARTBEAT", "HTTP_EVENTS_DEFAULT_MAX_AGE",
	"HTTP_EVENTS_READY_TIMEOUT", "HTTP_EVENTS_MAX_CHANNELS",
	"HTTP_EVENTS_CHANNEL_MAX_LENGTH", "HTTP_EVENTS_LAST_ID_MAX_LENGTH",
	"HttpEvent",
	"HttpEventSend",
	"HTTP_EVENT_SEND_TAKEN", "HTTP_EVENT_SEND_FULL", "HTTP_EVENT_SEND_TOO_LARGE",
	"HTTP_EVENT_SEND_CLOSED", "HTTP_EVENT_SEND_INVALID",
	"HttpEventPublish",
	"HTTP_EVENT_PUBLISH_TAKEN", "HTTP_EVENT_PUBLISH_TOO_LARGE",
	"HTTP_EVENT_PUBLISH_INVALID", "HTTP_EVENT_PUBLISH_ERROR",
	"http_event_stream_open", "http_event_stream_open_with", "http_event_stream_get_last_id",
	"http_event_stream_join", "http_event_stream_send_event", "http_event_stream_wait",
	"http_event_stream_ready", "http_event_stream_close",
	"http_event_stream_reference", "http_event_stream_release",
	"http_cerver_events_publish_event", "http_cerver_events_close", "http_cerver_events_count",
	"http_cerver_set_events_limits",
	"http_event_create", "http_event_stream_send", "http_cerver_events_publish"
]

# the streams that a cerver has at the same time
HTTP_EVENTS_DEFAULT_MAX_STREAMS = 1 << 10

# the bytes that wait in the queue of a client
HTTP_EVENTS_DEFAULT_MAX_QUEUE = 1 << 16

# the milliseconds between the messages that keep a stream alive
HTTP_EVENTS_DEFAULT_HEARTBEAT = 15000

# the milliseconds that a stream lives: its client connects again, and its permission is checked
HTTP_EVENTS_DEFAULT_MAX_AGE = 3600000

# the milliseconds that a stream has to call http_event_stream_ready ()
HTTP_EVENTS_READY_TIMEOUT = 30000

HTTP_EVENTS_MAX_CHANNELS = 16

# the most bytes of the name of a channel
HTTP_EVENTS_CHANNEL_MAX_LENGTH = 128

# the most bytes of the last id that a client sends
HTTP_EVENTS_LAST_ID_MAX_LENGTH = 1024

class HttpEvent (Structure):
	"""An event, that cerver copies: it can be released after the call that takes it.

	Attributes:
		name: What the page listens to as bytes, without line breaks; None for "message".
		id: What the client says when it connects again as bytes, without line breaks; None for none.
		data: The text as bytes, in UTF-8; it can have many lines.
		length: The bytes of the data.
	"""

	_fields_ = [
		("name", c_char_p),
		("id", c_char_p),
		("data", c_char_p),
		("length", c_size_t)
	]

HttpEventSend: TypeAlias = c_int # type: ignore

HTTP_EVENT_SEND_TAKEN = 0
# the queue has no place now: the caller waits (http_event_stream_wait ()) and sends it again, or stops
HTTP_EVENT_SEND_FULL = 1
# it is larger than the whole queue
HTTP_EVENT_SEND_TOO_LARGE = 2
HTTP_EVENT_SEND_CLOSED = 3
# its name or its id have a line break, or it is not UTF-8
HTTP_EVENT_SEND_INVALID = 4

HttpEventPublish: TypeAlias = c_int # type: ignore

# the streams of the channel have it, also when nobody listens
HTTP_EVENT_PUBLISH_TAKEN = 0
# it is larger than the queue of a client: nobody got it
HTTP_EVENT_PUBLISH_TOO_LARGE = 1
# its name or its id have a line break, or it is not UTF-8: nobody got it
HTTP_EVENT_PUBLISH_INVALID = 2
# no memory, or a cerver that stops: nobody got it
HTTP_EVENT_PUBLISH_ERROR = 3

http_event_stream_open = lib_function (
	"http_event_stream_open", [c_void_p], c_void_p,
	"""Answers a request with a stream of events, that goes on after its handler returns.

	The request ends when the stream closes: its handler does not send another response, and it does not complete the
	request. It needs CERVER_HANDLER_TYPE_EVENTS.

	Args:
		http_receive: The HttpReceive, in the handler of its endpoint.

	Returns:
		The HttpEventStream, valid until the handler returns (http_event_stream_reference ()). None when nothing was
		sent and the handler answers: without event loops, with HEAD or HTTP/1.0, over the most streams or while the
		cerver stops.
	"""
)

http_event_stream_open_with = lib_function (
	"http_event_stream_open_with", [c_void_p, c_void_p], c_void_p,
	"""Works like http_event_stream_open () with more headers, like the ones that a page of another origin needs.

	Args:
		http_receive: The HttpReceive.
		response: An HttpResponse whose headers are added, that stays with its owner; the ones that a stream sets
			(Content-Type, Cache-Control, X-Accel-Buffering) and the ones of a length are not used.

	Returns:
		The HttpEventStream or None, like http_event_stream_open ().
	"""
)

http_event_stream_get_last_id = lib_function (
	"http_event_stream_get_last_id", [c_void_p], c_char_p,
	"""Returns the id of the last event that the client got before it connected again.

	Args:
		stream: The HttpEventStream.

	Returns:
		The id as bytes, None when the client did not send one or it is not valid.
	"""
)

http_event_stream_join = lib_function (
	"http_event_stream_join", [c_void_p, c_char_p], c_uint8,
	"""Adds the stream to a channel, before http_event_stream_ready (). A channel exists while it has streams.

	The channel is what separates the clients: its name comes from the session of the request, never from a value
	that the client sent.

	Args:
		stream: The HttpEventStream.
		channel: The name as bytes, at most HTTP_EVENTS_CHANNEL_MAX_LENGTH.

	Returns:
		0 when its events are for the stream. 1 for a stream that is ready or closed, an invalid name or more than
		HTTP_EVENTS_MAX_CHANNELS.
	"""
)

http_event_stream_send_event = lib_function (
	"http_event_stream_send", [c_void_p, POINTER (HttpEvent)], HttpEventSend,
	"""Sends an HttpEvent to one stream, without waiting; http_event_stream_send () takes the values of Python.

	Args:
		stream: The HttpEventStream.
		event: The HttpEvent, with byref ().

	Returns:
		An HTTP_EVENT_SEND_* value.
	"""
)

http_event_stream_wait = lib_function (
	"http_event_stream_wait", [c_void_p, c_uint32], c_uint8,
	"""Waits until everything that was sent left the queue. It blocks its thread: never inside of a coroutine.

	Args:
		stream: The HttpEventStream.
		timeout: The most milliseconds.

	Returns:
		0 when the queue is empty, 1 when the stream is closed or the time ended.
	"""
)

http_event_stream_ready = lib_function (
	"http_event_stream_ready", [c_void_p], c_uint8,
	"""Tells that the client has what it missed: the live events that waited since the stream joined its channels leave
	now, and the next ones as they are published.

	A stream that is not ready in HTTP_EVENTS_READY_TIMEOUT milliseconds is closed.

	Args:
		stream: The HttpEventStream.

	Returns:
		0 when the stream is live. 1 for a closed stream, one that was already ready, or one with an event that was
		HTTP_EVENT_SEND_FULL and was not sent again.
	"""
)

http_event_stream_close = lib_function (
	"http_event_stream_close", [c_void_p], None,
	"""Closes the stream, after what it has in its queue; an EventSource connects again.

	Args:
		stream: The HttpEventStream.
	"""
)

http_event_stream_reference = lib_function (
	"http_event_stream_reference", [c_void_p], c_void_p,
	"""Keeps the stream after its handler returns; it can be used when it is closed.

	Args:
		stream: The HttpEventStream.

	Returns:
		The stream, released with http_event_stream_release ().
	"""
)

http_event_stream_release = lib_function (
	"http_event_stream_release", [c_void_p], None,
	"""Releases a reference of http_event_stream_reference (); it does not close the stream.

	Args:
		stream: The HttpEventStream.
	"""
)

http_cerver_events_publish_event = lib_function (
	"http_cerver_events_publish", [c_void_p, c_char_p, POINTER (HttpEvent), POINTER (c_uint)], HttpEventPublish,
	"""Sends an HttpEvent to every stream of a channel; http_cerver_events_publish () takes the values of Python.

	Args:
		http_cerver: The HttpCerver.
		channel: The name of the channel, as bytes.
		event: The HttpEvent, with byref ().
		streams: A c_uint with byref () for the streams that took it, or None.

	Returns:
		An HTTP_EVENT_PUBLISH_* value.
	"""
)

http_cerver_events_close = lib_function (
	"http_cerver_events_close", [c_void_p, c_char_p], c_uint,
	"""Closes every stream of a channel, like when a session ends or loses a permission.

	Args:
		http_cerver: The HttpCerver.
		channel: The name of the channel, as bytes.

	Returns:
		The streams that were closed.
	"""
)

http_cerver_events_count = lib_function (
	"http_cerver_events_count", [c_void_p, c_char_p], c_uint,
	"""Returns the streams of a channel.

	Args:
		http_cerver: The HttpCerver.
		channel: The name of the channel, as bytes.

	Returns:
		The count.
	"""
)

http_cerver_set_events_limits = lib_function (
	"http_cerver_set_events_limits", [c_void_p, c_uint, c_size_t, c_uint32, c_uint32], None,
	"""Sets the limits of the live events of a cerver, before it starts; 0 is the default of each one.

	Args:
		http_cerver: The HttpCerver.
		max_streams: The streams at the same time, HTTP_EVENTS_DEFAULT_MAX_STREAMS.
		max_queue: The bytes that wait for each client, HTTP_EVENTS_DEFAULT_MAX_QUEUE.
		heartbeat: The milliseconds between the messages that keep a stream alive, HTTP_EVENTS_DEFAULT_HEARTBEAT.
		max_age: The milliseconds that a stream lives, HTTP_EVENTS_DEFAULT_MAX_AGE.
	"""
)

def http_event_create (
	data: Any, name: str | bytes | None = None, id: str | bytes | None = None,
	encode: Callable [[Any], str | bytes] = http_json_encode
) -> HttpEvent:
	"""Creates an event from a value of Python.

	Args:
		data: The bytes or the text of the event as they are, or any other value that is encoded.
		name: What the page listens to, None for "message".
		id: What the client says when it connects again, None for none.
		encode: Returns the text of a value that is neither bytes nor str, JSON by default.

	Returns:
		The HttpEvent, that keeps its bytes alive.
	"""
	body = lib_c_string (data if (isinstance (data, (bytes, str))) else encode (data))

	return HttpEvent (lib_c_string (name), lib_c_string (id), body, len (body))

def http_event_stream_send (
	stream: int, data: Any, name: str | bytes | None = None, id: str | bytes | None = None,
	encode: Callable [[Any], str | bytes] = http_json_encode
) -> int:
	"""Sends an event to one stream, without waiting.

	Before http_event_stream_ready (), no other event is taken until the one that had no place is sent again, so the
	client never misses one.

	Args:
		stream: The HttpEventStream.
		data: The bytes or the text of the event as they are, or any other value that is encoded.
		name: What the page listens to, None for "message".
		id: What the client says when it connects again, None for none.
		encode: Returns the text of a value that is neither bytes nor str, JSON by default.

	Returns:
		An HTTP_EVENT_SEND_* value; HTTP_EVENT_SEND_FULL does not close the stream.
	"""
	event = http_event_create (data, name, id, encode)

	return http_event_stream_send_event (stream, byref (event))

def http_cerver_events_publish (
	http_cerver: int, channel: str | bytes, data: Any, name: str | bytes | None = None, id: str | bytes | None = None,
	encode: Callable [[Any], str | bytes] = http_json_encode
) -> tuple:
	"""Publishes an event to every stream of a channel, from any thread or coroutine.

	It never waits for a client: one whose queue has no place is closed, and it asks for what it missed when it connects
	again. It is one call for all of them, without code of Python for each client.

	In HTTP/2 an event that is published while the window of its stream is closed leaves when its client opens it, and a
	burst can leave up to twice HTTP_EVENTS_DEFAULT_MAX_QUEUE waiting for one client.

	Example:
		http_cerver_events_publish (http_cerver, f"organization:{organization}", {"status": "ready"}, name="report", id="1081")

	Args:
		http_cerver: The HttpCerver.
		channel: The name of the channel.
		data: The bytes or the text of the event as they are, or any other value that is encoded.
		name: What the page listens to, None for "message".
		id: What the client says when it connects again, None for none.
		encode: Returns the text of a value that is neither bytes nor str, JSON by default.

	Returns:
		The HTTP_EVENT_PUBLISH_* value and the streams that took the event.
	"""
	event = http_event_create (data, name, id, encode)
	streams = c_uint (0)

	result = http_cerver_events_publish_event (http_cerver, lib_c_string (channel), byref (event), byref (streams))

	return result, streams.value
