"""The streamed responses: the status and the headers, then the body in pieces."""

from ctypes import c_void_p, c_size_t, c_uint8, c_bool

from ...lib import lib_function

__all__ = [
	"http_response_stream_begin", "http_response_stream_write",
	"http_response_stream_end", "http_response_stream_end_with_trailers", "http_response_stream_is_active"
]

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
