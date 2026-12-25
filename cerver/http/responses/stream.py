"""The streamed responses: the status and the headers, then the body in pieces."""

from ctypes import c_void_p, c_size_t, c_uint8, c_bool
from typing import Any, Iterable, Iterator

from ...lib import lib_function
from ...utils.log import cerver_log_error

from ..cerver.receive import http_receive_get_endpoint, http_receive_is_head
from ..content import HTTP_CONTENT_TYPE_BIN
from ..requests.methods import REQUEST_METHOD_HEAD
from ..status import HTTP_STATUS_OK
from ..tree import http_endpoint_get_method

from .core import http_response_add_content_type_header
from .core import http_response_create, http_response_delete
from .core import http_response_fields, http_response_fields_add, http_response_fields_have

__all__ = [
	"http_response_stream_begin", "http_response_stream_write",
	"http_response_stream_end", "http_response_stream_end_with_trailers", "http_response_stream_is_active",
	"http_response_stream_send"
]

# the small pieces are joined until they have this size, to not make a send for each one
STREAM_BUFFER_SIZE = 1 << 14

CONTENT_TYPE_NAME = b"Content-Type"

http_response_stream_begin = lib_function (
	"http_response_stream_begin", [c_void_p, c_void_p], c_uint8,
	"""Sends the status and the headers of a response without Content-Length.

	The body is chunked to an HTTP/1.1 client, and it ends when the connection closes for an
	HTTP/1.0 one. Cerver ends a stream that its handler did not end.

	Args:
		http_receive: The HttpReceive of the request.
		response: The HttpResponse with the status and the headers.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_stream_write = lib_function (
	"http_response_stream_write", [c_void_p, c_void_p, c_size_t], c_uint8,
	"""Sends a piece of the body of a stream.

	Args:
		http_receive: The HttpReceive of the request.
		data: The bytes of the piece.
		length: Their length.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_stream_end = lib_function (
	"http_response_stream_end", [c_void_p], c_uint8,
	"""Ends a stream.

	Args:
		http_receive: The HttpReceive of the request.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_stream_end_with_trailers = lib_function (
	"http_response_stream_end_with_trailers", [c_void_p, c_void_p], c_uint8,
	"""Ends a stream with trailers, the headers that are only known after the body was sent (since cerver 2.1b-26).

	In HTTP/1.1 the trailers follow the last chunk (RFC 9112 section 7.1.2), and in HTTP/2 they are the header
	block that ends the stream (RFC 9113 section 8.1). The response that began the stream should name them in its
	Trailer header. They are not sent to a client of HTTP/1.0, whose stream is not chunked, nor in the response of
	a HEAD request.

	Args:
		http_receive: The HttpReceive of the request.
		trailers: An HttpResponse whose headers are the trailers (http_response_header_add (),
			http_response_header_add_with_name ()); only its headers are read and it stays with its owner. None, or
			one without headers, ends the stream like http_response_stream_end ().

	Returns:
		0 when the stream was ended or it was already ended, 1 for a NULL receive, a stream that was not begun or
		that failed, or an end that was not sent.
	"""
)

http_response_stream_is_active = lib_function (
	"http_response_stream_is_active", [c_void_p], c_bool,
	"""Returns if a stream was begun and not ended.

	Args:
		http_receive: The HttpReceive of the request.

	Returns:
		True while it is active.
	"""
)

def stream_close (iterator: Any, source: Any) -> None:
	"""Closes an iterator, so the finally blocks of a generator run now, and what it came from when it is another object."""
	try:
		if (hasattr (iterator, "close")):
			iterator.close ()

	finally:
		if ((source is not iterator) and hasattr (source, "close")):
			source.close ()

def stream_begin (http_receive: int, status: int, content_type: int, fields: list) -> bool:
	"""Sends the headers of a stream, returns False if they were not sent."""
	response = http_response_create (status, None, 0)
	if (not response):
		raise RuntimeError ("The response could not be created")

	try:
		if (not http_response_fields_have (fields, CONTENT_TYPE_NAME)):
			http_response_add_content_type_header (response, content_type)

		http_response_fields_add (response, fields)

		return http_response_stream_begin (http_receive, response) == 0

	finally:
		http_response_delete (response)

def stream_is_head (http_receive: int) -> bool:
	"""Returns if a request is a HEAD one, by the GET route of its path or by a HEAD route."""
	endpoint = http_receive_get_endpoint (http_receive)

	return http_receive_is_head (http_receive) or (bool (endpoint) and (http_endpoint_get_method (endpoint) == REQUEST_METHOD_HEAD))

def stream_joined (pieces: Iterator [bytes]) -> Iterator [bytes]:
	"""Joins the small pieces of a body until they have the size of a send."""
	joined = bytearray ()

	for piece in pieces:
		joined += piece
		if (len (joined) >= STREAM_BUFFER_SIZE):
			yield bytes (joined)
			joined.clear ()

	if (joined):
		yield bytes (joined)

def http_response_stream_send (
	http_receive: int, pieces: Iterable [bytes],
	status: int = HTTP_STATUS_OK, content_type: int = HTTP_CONTENT_TYPE_BIN, headers: dict | None = None
) -> bool:
	"""Sends the pieces of a body as they are produced, joining the small ones.

	The first bytes are produced before the headers are sent, so an error there can still be answered with its own
	status. An error after them is raised too, but the client already has a 200: cerver ends the stream, so the client
	gets a body that looks complete and is not. The log says it.

	The headers are sent with the first 16 KiB of the body, or at its end if it is smaller. The request keeps its thread
	until the end. The pieces of a HEAD request to a route are not produced; the ones of the catch all handler are,
	and nothing of them is sent.

	Args:
		http_receive: The HttpReceive of the request.
		pieces: The bytes of the body, usually a generator. It is always closed, so the finally blocks of one that started run;
			Python does not run any code of a generator that never started, like the one of a HEAD request.
		status: An HTTP_STATUS_* value.
		content_type: An HTTP_CONTENT_TYPE_* value, a Content-Type in the headers replaces it.
		headers: More headers by their name, see http_response_fields ().

	Returns:
		True when everything was sent, False if the client left before the end.

	Raises:
		ValueError: If a header can not be sent.
	"""
	iterator = iter (pieces)
	begun = False

	try:
		fields = http_response_fields (headers)

		if (stream_is_head (http_receive)):
			return stream_begin (http_receive, status, content_type, fields)

		joined = stream_joined (iterator)
		piece = next (joined, b"")

		sent = begun = stream_begin (http_receive, status, content_type, fields)
		while (sent and piece):
			sent = http_response_stream_write (http_receive, piece, len (piece)) == 0
			if (sent):
				piece = next (joined, b"")

		return sent and (http_response_stream_end (http_receive) == 0)

	except BaseException:
		if (begun):
			cerver_log_error ("A stream failed after its first bytes, its client got an incomplete body")

		raise

	finally:
		stream_close (iterator, pieces)
