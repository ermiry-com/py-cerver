"""A web server of the e2e tier that serves HTTP/2 (cerver 2.1b-26), started by the tests as a subprocess.

Its HttpCerver serves HTTP/2 with http_cerver_set_http2 (): without TLS it takes the connections that start with
the preface of HTTP/2 (prior knowledge), and the ones of HTTP/1.1 on the same port. Its handlers are the ones of
HTTP/1.1:

- GET /api/h2/hello answers JSON
- POST /api/h2/echo answers the body that it got and its length
- POST /api/h2/upload reads its body by pieces (cerver 2.1b-31) and answers what it got, with its trailer
- POST /api/h2/upload/ignored answers without reading its body
- GET /api/h2/upload/error answers the last error of a body that was read by pieces
- GET /api/h2/trailers streams its body in pieces and ends it with trailers
- GET /api/h2/large answers a body that does not fit in the output of its stream (cerver 2.1b-32)
- GET /api/h2/priority/later is the least urgent response (cerver 2.1b-33)
- GET /api/h2/priority/endpoint, /api/h2/priority/group/item and /api/h2/priority/response are the most urgent ones,
  each one with its own way to set it
- GET /api/h2/stats answers the stats of HTTP/2 of the cerver, and how many times the handler of the upload ran
- GET /api/h2/moved is a redirect to /api/h2/hello
- GET /api/h2/loop is a redirect to itself
- /ws/echo is a WebSocket that answers each message with itself

The threads and the event loops serve HTTP/2 (cerver 2.1b-32): with CERVER_TEST_HANDLER=poll the cerver does not
start, and the process exits with an error.

Usage: http2.py <port> <http1|http2> [<chain> <key>], http1 for the same server without HTTP/2, and the certificate of
its TLS, that offers in ALPN what the server speaks
"""

import errno
import sys
import zlib
from ctypes import c_void_p

from cerver import cerver_create_web, cerver_run, cerver_set_handler_type
from cerver import cerver_set_reusable_address_flags, cerver_set_thpool_n_threads
from cerver.http import HTTP_CONTENT_TYPE_TXT, HTTP_STATUS_FOUND, HTTP_STATUS_OK
from cerver.http import http_cerver_get, http_cerver_group_create, http_cerver_set_not_found_handler
from cerver.http import http_cerver_set_http2, http_cerver_set_http2_settings
from cerver.http import http2_settings, http2_stats
from cerver.http import HTTP2_PRIORITY_URGENCIES
from cerver.http import http_group_set_priority
from cerver.http import http_request_body_is_streaming
from cerver.http import http_request_body_stream
from cerver.http import http_request_get_body
from cerver.http import http_request_get_protocol_version
from cerver.http import http_request_get_scheme
from cerver.http import http_request_get_trailers_count
from cerver.http import http_request_trailer
from cerver.http import http_response_add_content_type_header, http_response_get, http_response_return
from cerver.http import http_response_header_add_with_name, http_response_set_status
from cerver.http import http_response_stream_begin, http_response_stream_end_with_trailers
from cerver.http import http_response_stream_write
from cerver.http import http_response_compile, http_response_send
from cerver.http import http_response_add_content_length_header
from cerver.http import http_response_set_data_ref
from cerver.http import http_response_set_priority
from cerver.http import http_send_response
from cerver.http import websockets as ws
from cerver.http.decorators import HttpGroup
from cerver.tls import cerver_set_tls
from cerver.tls import tls_settings_add_certificate
from cerver.tls import tls_settings_create
from cerver.tls import tls_settings_set_alpn
from cerver.types.string import string_bytes

from handler import handler_type
from handler import keep_alive_configure

HTTP2_NAME = b"pycerver-http2"

# a connection uses at most a half of them, and a test needs three requests at once
HTTP2_THREADS = 8
HTTP2_CONNECTION_QUEUE = 16

# the argument of the server with HTTP/2
HTTP2_ARGUMENT = "http2"

HTTP2_ALPN = b"h2,http/1.1"
HTTP1_ALPN = b"http/1.1"

# the streams of a connection, less than the default so the settings of the cerver are the ones that it sends
HTTP2_MAX_CONCURRENT_STREAMS = 32

# the largest body that is kept in memory for its handler, and what waits for its client in a stream
HTTP2_MAX_BUFFERED_SIZE = 1 << 18
HTTP2_MAX_STREAM_OUTPUT = 1 << 14

LARGE_TEXT = "x" * (1 << 20)

# the body of the responses with a priority, that fits in the output of a stream
PRIORITY_TEXT = b"y" * (1 << 13)

URGENCY_FIRST = 0
URGENCY_LAST = HTTP2_PRIORITY_URGENCIES - 1

STREAM_PIECES = [b"first piece\n", b"second piece\n", b"last piece\n"]

TRAILER_HEADER = b"Trailer"
CHECKSUM_HEADER = b"X-Checksum"
STATUS_HEADER = b"X-Stream-Status"
STATUS_VALUE = b"complete"

CHECKSUM_FORMAT = "{:08x}"

# the limit of a body that is read by pieces, and the most bytes of each piece
UPLOAD_MAX_BODY_SIZE = 1 << 20
UPLOAD_PIECE_SIZE = 1 << 12

LOCATION_HEADER = b"Location"
MOVED_LOCATION = b"/api/h2/hello"
LOOP_LOCATION = b"/api/h2/loop"

def _checksum () -> bytes:
	"""The checksum of the pieces of the stream, that is only sent after them."""
	return CHECKSUM_FORMAT.format (zlib.crc32 (b"".join (STREAM_PIECES))).encode ("utf-8")

def _trailers_send (http_receive) -> int:
	"""Ends the stream with its checksum and its status as trailers."""
	trailers = http_response_get ()
	http_response_header_add_with_name (trailers, CHECKSUM_HEADER, _checksum ())
	http_response_header_add_with_name (trailers, STATUS_HEADER, STATUS_VALUE)

	result = http_response_stream_end_with_trailers (http_receive, trailers)
	http_response_return (trailers)

	return result

def _stream (http_receive) -> None:
	"""A body in pieces, whose response names its trailers."""
	response = http_response_get ()
	http_response_set_status (response, HTTP_STATUS_OK)
	http_response_add_content_type_header (response, HTTP_CONTENT_TYPE_TXT)
	http_response_header_add_with_name (response, TRAILER_HEADER, CHECKSUM_HEADER + b", " + STATUS_HEADER)

	if (not http_response_stream_begin (http_receive, response)):
		for piece in STREAM_PIECES:
			http_response_stream_write (http_receive, piece, len (piece))

		_trailers_send (http_receive)

	http_response_return (response)

def _moved (http_receive, location: bytes) -> None:
	response = http_response_get ()
	http_response_set_status (response, HTTP_STATUS_FOUND)
	http_response_header_add_with_name (response, LOCATION_HEADER, location)
	http_response_compile (response)
	http_response_send (response, http_receive)
	http_response_return (response)

def _priority_send (http_receive, urgency: int | None = None) -> None:
	"""A small response, with its own priority or with the one of its endpoint."""
	response = http_response_get ()
	http_response_set_status (response, HTTP_STATUS_OK)
	http_response_add_content_type_header (response, HTTP_CONTENT_TYPE_TXT)
	http_response_add_content_length_header (response, len (PRIORITY_TEXT))
	http_response_set_data_ref (response, PRIORITY_TEXT, len (PRIORITY_TEXT))
	if (urgency is not None):
		http_response_set_priority (response, urgency, False)

	http_response_compile (response)
	http_response_send (response, http_receive)
	http_response_return (response)

def _priority_routes (group: HttpGroup) -> None:
	@group.get ("later", urgency=URGENCY_LAST)
	def later_handler (http_receive, request):
		_priority_send (http_receive)

	@group.get ("endpoint", urgency=URGENCY_FIRST)
	def endpoint_handler (http_receive, request):
		_priority_send (http_receive)

	# the one of the response is used before the one of its endpoint
	@group.get ("response", urgency=URGENCY_LAST)
	def response_handler (http_receive, request):
		_priority_send (http_receive, URGENCY_FIRST)

	urgent = group.subgroup ("group")
	http_group_set_priority (urgent.group, URGENCY_FIRST, False)

	@urgent.get ("item")
	def item_handler (http_receive, request):
		_priority_send (http_receive)

def _socket_message (web_socket, opcode, data) -> None:
	ws.http_web_socket_send (web_socket, opcode, data, len (data))

def _upload (request) -> dict:
	"""Reads a body by pieces, only its length and its checksum are kept."""
	length, checksum, largest = 0, 0, 0
	for piece in http_request_body_stream (request, UPLOAD_PIECE_SIZE):
		length += len (piece)
		checksum = zlib.crc32 (piece, checksum)
		largest = max (largest, len (piece))

	return {
		"streaming": http_request_body_is_streaming (request),
		"body": string_bytes (http_request_get_body (request)) is not None,
		"version": http_request_get_protocol_version (request),
		"scheme": http_request_get_scheme (request).decode ("utf-8"),
		"length": length, "checksum": CHECKSUM_FORMAT.format (checksum), "largest": largest,
		"trailers": http_request_get_trailers_count (request),
		"trailer": (http_request_trailer (request, CHECKSUM_HEADER) or b"").decode ("utf-8"),
		"missing": http_request_trailer (request, STATUS_HEADER) is None
	}

def _stats (http_cerver: c_void_p) -> dict:
	stats = http2_stats (http_cerver)

	return {name: getattr (stats, name) for name, _ in type (stats)._fields_}

def _routes (http_cerver: c_void_p) -> None:
	group = HttpGroup.create (http_cerver, "api/h2")

	@group.get ("hello")
	def hello_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"msg": "Hello from HTTP/2!"})

	@group.post ("echo")
	def echo_handler (http_receive, request):
		body = string_bytes (http_request_get_body (request)) or b""
		http_send_response (http_receive, HTTP_STATUS_OK, {"body": body.decode ("utf-8"), "length": len (body)})

	errors = {}
	uploads = []

	# after an error of the body cerver answers the request, a 413 for the one over the limit
	@group.post ("upload", body_streaming=True, max_body_size=UPLOAD_MAX_BODY_SIZE)
	def upload_handler (http_receive, request):
		uploads.append (http_request_get_protocol_version (request))

		try:
			http_send_response (http_receive, HTTP_STATUS_OK, _upload (request))

		except OSError as error:
			errors["last"] = {"type": type (error).__name__, "errno": errno.errorcode[error.errno]}

	@group.post ("upload/ignored", body_streaming=True)
	def upload_ignored_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"msg": "The body was not read"})

	@group.get ("upload/error")
	def upload_error_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, errors.pop ("last", {}))

	@group.get ("trailers")
	def trailers_handler (http_receive, request):
		_stream (http_receive)

	@group.get ("large")
	def large_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"text": LARGE_TEXT})

	@group.get ("stats")
	def stats_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {**_stats (http_cerver), "uploads": len (uploads)})

	@group.get ("moved")
	def moved_handler (http_receive, request):
		_moved (http_receive, MOVED_LOCATION)

	@group.get ("loop")
	def loop_handler (http_receive, request):
		_moved (http_receive, LOOP_LOCATION)

	_priority_routes (group.subgroup ("priority"))

	sockets = http_cerver_group_create (http_cerver, b"ws")
	ws.http_group_web_socket_add (sockets, b"echo", ws.web_socket_handlers (on_message=_socket_message))

def _http2 (http_cerver: c_void_p) -> int:
	"""Serves HTTP/2 with less streams in a connection and less bytes in memory than the default settings."""
	settings = http2_settings ()
	settings.max_concurrent_streams = HTTP2_MAX_CONCURRENT_STREAMS
	settings.max_buffered_size = HTTP2_MAX_BUFFERED_SIZE
	settings.max_stream_output = HTTP2_MAX_STREAM_OUTPUT

	return http_cerver_set_http2 (http_cerver, True) | http_cerver_set_http2_settings (http_cerver, settings)

def _tls (cerver: c_void_p, http2: bool, chain: bytes, key: bytes) -> int:
	settings = tls_settings_create ()
	failed = tls_settings_add_certificate (settings, chain, key)
	failed |= tls_settings_set_alpn (settings, HTTP2_ALPN if (http2) else HTTP1_ALPN)

	return failed | cerver_set_tls (cerver, settings)

def main (port: int, http2: bool, certificate: list) -> int:
	cerver = cerver_create_web (HTTP2_NAME, port, HTTP2_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, handler_type ())
	cerver_set_thpool_n_threads (cerver, HTTP2_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	http_cerver = http_cerver_get (cerver)
	keep_alive_configure (http_cerver)
	http_cerver_set_not_found_handler (http_cerver)

	_routes (http_cerver)

	failed = _http2 (http_cerver) if (http2) else 0
	if (certificate):
		failed |= _tls (cerver, http2, *certificate)

	return failed or cerver_run (cerver)

if __name__ == "__main__":
	sys.exit (main (
		int (sys.argv[1]), sys.argv[2] == HTTP2_ARGUMENT, [path.encode ("utf-8") for path in sys.argv[3:]]
	))
