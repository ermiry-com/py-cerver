"""HTTP/2 end to end (cerver 2.1b-26): the server of e2e/http2.py, that serves HTTP/2 with prior knowledge and
HTTP/1.1 on the same port, with a client of the h2 package of Python over a plain socket.

The tier runs it with threads and with event loops, that serve HTTP/2 since cerver 2.1b-32. A cerver with poll that
was asked for HTTP/2 does not start: the server exits with an error before it listens.
"""

import http.client
import json
import os
import signal
import socket
import time
import pytest
import zlib
from contextlib import closing
from http import HTTPStatus
from pathlib import Path

import h2.config
import h2.connection
import h2.errors
import h2.events
import h2.settings

from cerver import cerver_set_handler_type
from cerver.http import HTTP2_FRAME_HEADER_SIZE
from cerver.http import HTTP2_FRAME_TYPE_DATA
from cerver.http import HTTP2_FRAME_TYPE_GOAWAY
from cerver.http import HTTP2_STREAM_ID_MAX
from cerver.http import HTTP2_WINDOW_DEFAULT_SIZE
from cerver.http import HTTP_PROTOCOL_VERSION_1_1
from cerver.http import HTTP_PROTOCOL_VERSION_2
from cerver.http import HttpIdempotency
from cerver.http import HttpIdempotencyMemoryStore
from cerver.http import HttpJson
from cerver.http import HttpResult
from cerver.http import http2_frame_header_parse
from cerver.http import http2_frame_word_read
from cerver.http import http2_settings
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_limiter_create
from cerver.http import http_cerver_set_http2
from cerver.http import http_cerver_set_http2_settings
from cerver.http import http_group
from cerver.http import http_group_set_body_streaming
from cerver.http import http_json
from cerver.http import http_limiter_set_rate
from cerver.http import http_response_create
from cerver.http import http_response_csv_send
from cerver.http import http_response_delete
from cerver.http import http_response_stream_begin
from cerver.http import http_response_stream_end
from cerver.http import http_response_stream_send
from cerver.http import http_response_stream_write
from cerver.http.mcp import MCP_VERSION
from cerver.http.mcp import HttpMcp
from cerver.testing import HttpTestClient

from e2e.conftest import SERVER_ADDRESS, REQUEST_SECONDS, RESPONSE_SIZE
from e2e.conftest import e2e_raw, output, port_is_open, start, stop, wait_listening

from handler import handler_type

pytestmark = [pytest.mark.e2e]

LEAVE_SCRIPT = Path (__file__).parent / "leave.py"
HTTP2_SCRIPT = Path (__file__).parent / "http2.py"

HTTP2_PORT = 8086

# the argument of e2e/http2.py for the same server without HTTP/2, and its port
HTTP1_ARGUMENT = "http1"
HTTP2_ARGUMENT = "http2"
HTTP1_PORT = 8085

HTTP2_PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"

# e2e/handler.py: the server keeps its connections between requests
KEEP_ALIVE_ENVIRONMENT = {"CERVER_TEST_KEEP_ALIVE": "1"}
CONNECTION_CLOSE = b"connection: close"

# the requests of a connection that is kept
KEPT_REQUESTS = 3

HANDLER_VARIABLE = "CERVER_TEST_HANDLER"
HANDLER_POLL = "poll"
HANDLER_EVENTS = "events"

STATUS_OK_CODE = 200

# the window of a stream and of a connection before any WINDOW_UPDATE (RFC 9113 section 6.9.2)
HTTP2_DEFAULT_WINDOW = 65535

OUTPUT_PIECE = b"z" * (1 << 12)
OUTPUT_PIECES = 128
OUTPUT_SETTLE_SECONDS = 0.5

# the seconds that the server with poll has to fail its start
FAILED_START_SECONDS = 16

AUTHORITY = "localhost"
SCHEME = "http"

HELLO_PATH = "/api/h2/hello"
ECHO_PATH = "/api/h2/echo"
UPLOAD_PATH = "/api/h2/upload"
UPLOAD_ERROR_PATH = "/api/h2/upload/error"
UPLOAD_IGNORED_PATH = "/api/h2/upload/ignored"
TRAILERS_PATH = "/api/h2/trailers"
LARGE_PATH = "/api/h2/large"
LATER_PATH = "/api/h2/priority/later"
ENDPOINT_PATH = "/api/h2/priority/endpoint"
GROUP_PATH = "/api/h2/priority/group/item"
RESPONSE_PATH = "/api/h2/priority/response"
STATS_PATH = "/api/h2/stats"
MISSING_PATH = "/api/h2/missing"

HELLO_BODY = {"msg": "Hello from HTTP/2!"}

ECHO_TEXT = "ñandú, añejo y café"

# a body larger than a frame of the default size, in more than one DATA frame
LARGE_BODY_SIZE = 1 << 15
LARGE_BODY_CHARACTER = "x"

# the text of the large response and the max_buffered_size of the settings of e2e/http2.py
LARGE_TEXT_SIZE = 1 << 20
MAX_BUFFERED_SIZE = 1 << 18

# the limit and the pieces of the upload of e2e/http2.py
UPLOAD_MAX_BODY_SIZE = 1 << 20
UPLOAD_PIECE_SIZE = 1 << 12

UPLOAD_CHUNK = b"0123456789abcdef" * (1 << 10)

# the tries to read the error of a client that left, and the seconds between them
ERROR_TRIES = 40
ERROR_WAIT_SECONDS = 0.1

# the priority header of a response with the most urgent one
PRIORITY_HEADER = b"priority"
PRIORITY_VALUE = b"u=0, i=?0"

# the seconds for the two responses to wait for the window of their connection
PRIORITY_WAIT_SECONDS = 0.25

# the first GOAWAY of a connection that ends has the largest stream, the last one the last stream that was taken
GOAWAY_LAST_STREAMS = [HTTP2_STREAM_ID_MAX, 1]

# a cerver that leaves (tests/e2e/leave.py): the wait of its stop, that is longer than its slow request
LEAVE_MODE = "run"
LEAVE_MILLISECONDS = 6000
LEAVE_SLOW_STREAM = 3
LEAVE_SENT_SECONDS = 0.2
LEAVE_PLAIN_PATH = "/api/plain"
LEAVE_SLOW_PATH = "/api/slow"

# the streams sent at once in one connection
CONCURRENT_STREAMS = 8

# the max_concurrent_streams of the settings of e2e/http2.py
MAX_CONCURRENT_STREAMS = 32

STATUS_OK = b"200"
STATUS_NOT_FOUND = b"404"
STATUS_TOO_LARGE = b"413"

# the pieces and the trailers of e2e/http2.py
STREAM_PIECES = [b"first piece\n", b"second piece\n", b"last piece\n"]
CHECKSUM_HEADER = b"x-checksum"
STATUS_HEADER = b"x-stream-status"
STATUS_VALUE = b"complete"
CHECKSUM_FORMAT = "{:08x}"

# more than what is joined before the headers of a stream are sent
CUT_SIZE = 1 << 15

# a client gets its request back after the test
LIMITER_MILLISECONDS = 600000

class Http2Response:

	def __init__ (self):
		self.headers = {}
		self.body = b""
		self.trailers = {}
		self.ended = False
		self.reset = None

	@property
	def status (self) -> bytes:
		return self.headers.get (b":status")

class Http2Client:
	"""A connection of HTTP/2 with prior knowledge, whose streams are sent at once and read until they end."""

	def __init__ (self, port: int):
		self.socket = socket.create_connection ((SERVER_ADDRESS, port), timeout=REQUEST_SECONDS)
		self.connection = h2.connection.H2Connection (
			config=h2.config.H2Configuration (client_side=True, header_encoding=None)
		)
		self.responses = {}
		self.settings = {}

		# False keeps closed the windows of what is read
		self.acknowledges = True

		self.connection.initiate_connection ()
		self._flush ()

	def _flush (self) -> None:
		self.socket.sendall (self.connection.data_to_send ())

	def _data (self, stream_id: int, body: bytes) -> None:
		"""Sends a body in DATA frames of the size that the cerver takes, the last one ends the stream."""
		size = self.connection.max_outbound_frame_size
		pieces = [body[start:start + size] for start in range (0, len (body), size)] or [b""]

		for position, piece in enumerate (pieces):
			while (self.connection.local_flow_control_window (stream_id) < len (piece)):
				self._receive ()

			self.connection.send_data (stream_id, piece, end_stream=(position == (len (pieces) - 1)))

	def request (self, method: str, path: str, body: bytes | None = None, headers: list | None = None) -> int:
		stream_id = self.connection.get_next_available_stream_id ()

		fields = [(":method", method), (":scheme", SCHEME), (":authority", AUTHORITY), (":path", path)]
		fields += (headers or [])
		if (body is not None):
			fields.append (("content-length", str (len (body))))

		self.responses[stream_id] = Http2Response ()
		self.connection.send_headers (stream_id, fields, end_stream=(body is None))
		if (body is not None):
			self._data (stream_id, body)

		self._flush ()

		return stream_id

	def announce (self, path: str, length: int) -> int:
		"""Sends only the head of a request, with the length of a body that does not follow."""
		stream_id = self.connection.get_next_available_stream_id ()

		self.connection.send_headers (stream_id, [
			(":method", "POST"), (":scheme", SCHEME), (":authority", AUTHORITY), (":path", path),
			("content-length", str (length))
		])
		self._flush ()
		self.responses[stream_id] = Http2Response ()

		return stream_id

	def upload (self, path: str, body: bytes, trailers: list) -> int:
		"""Sends a body of one frame, whose stream ends with trailers."""
		stream_id = self.connection.get_next_available_stream_id ()

		self.responses[stream_id] = Http2Response ()
		self.connection.send_headers (
			stream_id, [(":method", "POST"), (":scheme", SCHEME), (":authority", AUTHORITY), (":path", path)]
		)
		self.connection.send_data (stream_id, body)
		self.connection.send_headers (stream_id, trailers, end_stream=True)
		self._flush ()

		return stream_id

	def _event (self, event) -> None:
		response = self.responses.get (getattr (event, "stream_id", None))

		if (isinstance (event, h2.events.ResponseReceived)):
			response.headers = dict (event.headers)

		elif (isinstance (event, h2.events.DataReceived)):
			response.body += event.data
			if (self.acknowledges):
				self.connection.acknowledge_received_data (event.flow_controlled_length, event.stream_id)

		elif (isinstance (event, h2.events.TrailersReceived)):
			response.trailers = dict (event.headers)

		elif (isinstance (event, h2.events.StreamEnded)):
			response.ended = True

		elif (isinstance (event, h2.events.StreamReset)):
			response.reset = event.error_code
			response.ended = True

		elif (isinstance (event, h2.events.RemoteSettingsChanged)):
			self.settings.update ({setting: value.new_value for setting, value in event.changed_settings.items ()})

	def _receive (self) -> None:
		"""Sends what is ready and reads once."""
		self._flush ()

		data = self.socket.recv (RESPONSE_SIZE)
		assert data, "the cerver closed the connection"

		for event in self.connection.receive_data (data):
			self._event (event)

		self._flush ()

	def receive_until (self, condition) -> None:
		"""Reads until a condition of the responses."""
		while (not condition ()):
			self._receive ()

	def window (self, size: int, stream_id: int | None = None) -> None:
		"""Opens the window of a stream, or the one of the connection."""
		self.connection.increment_flow_control_window (size, stream_id)
		self._flush ()

	def rest (self) -> bytes:
		"""Reads the bytes that are left without h2, that takes nothing after a GOAWAY."""
		pieces = []
		piece = self.socket.recv (RESPONSE_SIZE)
		while (piece):
			pieces.append (piece)
			piece = self.socket.recv (RESPONSE_SIZE)

		return b"".join (pieces)

	def reset (self, stream_id: int) -> None:
		"""Leaves a stream before its end."""
		self.connection.reset_stream (stream_id)
		self._flush ()

	def wait (self) -> dict:
		"""Reads until every stream ended, returns the responses by their stream."""
		while (not all (response.ended for response in self.responses.values ())):
			self._receive ()

		return self.responses

	def close (self) -> None:
		self.connection.close_connection ()
		self._flush ()
		self.socket.close ()

def http2_request (method: str, path: str, body: bytes | None = None) -> Http2Response:
	client = Http2Client (HTTP2_PORT)

	stream_id = client.request (method, path, body)
	response = client.wait ()[stream_id]

	client.close ()

	return response

def http1_get (path: str, port: int = HTTP2_PORT) -> bytes:
	request = f"GET {path} HTTP/1.1\r\nHost: {AUTHORITY}\r\nConnection: close\r\n\r\n"

	return e2e_raw (request.encode ("utf-8"), port)

def http1_body (response: bytes) -> bytes:
	return response.split (b"\r\n\r\n", 1)[1]

def http1_chunked (path: str, chunks: list, trailers: bytes = b"", end: bool = True) -> bytes:
	"""A request of HTTP/1.1 without its length, whose client can leave before its end."""
	request = f"POST {path} HTTP/1.1\r\nHost: {AUTHORITY}\r\nConnection: close\r\nTransfer-Encoding: chunked\r\n\r\n"

	parts = [request.encode ("utf-8")] + [f"{len (chunk):x}\r\n".encode ("utf-8") + chunk + b"\r\n" for chunk in chunks]
	if (end):
		parts.append (b"0\r\n" + trailers + b"\r\n")

	return b"".join (parts)

def upload_error () -> dict:
	"""The error of the last body that was read by pieces, waits until its handler has it."""
	result = {}
	for _ in range (ERROR_TRIES):
		result = json.loads (http1_body (http1_get (UPLOAD_ERROR_PATH)))
		if (result):
			break

		time.sleep (ERROR_WAIT_SECONDS)

	return result

def stats () -> dict:
	"""The stats of HTTP/2 of the cerver, asked with HTTP/1.1 so they do not count."""
	return json.loads (http1_body (http1_get (STATS_PATH)))

def uploads_wait (expected: int) -> bool:
	"""Waits until the handler of the upload ran a number of times."""
	for _ in range (ERROR_TRIES):
		if (stats ()["uploads"] == expected):
			return True

		time.sleep (ERROR_WAIT_SECONDS)

	return False

def http2_frames (data: bytes) -> list:
	"""The type and the payload of each frame."""
	frames = []

	while (data):
		frame = http2_frame_header_parse (data[:HTTP2_FRAME_HEADER_SIZE])
		frames.append ((frame.type, data[HTTP2_FRAME_HEADER_SIZE:HTTP2_FRAME_HEADER_SIZE + frame.length]))
		data = data[HTTP2_FRAME_HEADER_SIZE + frame.length:]

	return frames

def goaway_streams (data: bytes) -> list:
	"""The last stream of each GOAWAY frame."""
	return [http2_frame_word_read (payload) for number, payload in http2_frames (data) if (number == HTTP2_FRAME_TYPE_GOAWAY)]

def http2_body (data: bytes) -> bytes:
	"""The body of the only response of the frames."""
	return b"".join (payload for number, payload in http2_frames (data) if (number == HTTP2_FRAME_TYPE_DATA))

@pytest.fixture (scope="module")
def http2_server ():
	process = start (["python3", "-u", str (HTTP2_SCRIPT), str (HTTP2_PORT), HTTP2_ARGUMENT])

	if (not wait_listening (process, HTTP2_PORT)):
		stop (process)
		pytest.fail (f"the server did not listen:\n{output (process)}")

	yield process

	code = stop (process)

	assert code == 0, f"the server exited {code}:\n{output (process)}"

class TestHttp2:

	def test_get (self, http2_server):
		response = http2_request ("GET", HELLO_PATH)

		assert response.status == STATUS_OK, output (http2_server)
		assert response.reset is None
		assert json.loads (response.body) == HELLO_BODY
		assert response.headers[b"content-type"].startswith (b"application/json")

	def test_post_with_a_body (self, http2_server):
		body = ECHO_TEXT.encode ("utf-8")

		response = http2_request ("POST", ECHO_PATH, body)

		assert response.status == STATUS_OK, output (http2_server)
		assert json.loads (response.body) == {"body": ECHO_TEXT, "length": len (body)}

	def test_post_with_a_body_of_many_frames (self, http2_server):
		body = (LARGE_BODY_CHARACTER * LARGE_BODY_SIZE).encode ("utf-8")

		response = http2_request ("POST", ECHO_PATH, body)

		assert response.status == STATUS_OK, output (http2_server)
		assert json.loads (response.body)["length"] == LARGE_BODY_SIZE

	def test_a_route_that_does_not_exist (self, http2_server):
		assert http2_request ("GET", MISSING_PATH).status == STATUS_NOT_FOUND

	def test_the_response_has_no_fields_of_http_1_1 (self, http2_server):
		response = http2_request ("GET", HELLO_PATH)

		assert b"connection" not in response.headers
		assert b"keep-alive" not in response.headers
		assert b"transfer-encoding" not in response.headers

	def test_the_settings_of_the_cerver (self, http2_server):
		client = Http2Client (HTTP2_PORT)
		client.request ("GET", HELLO_PATH)
		client.wait ()
		client.close ()

		assert client.settings.get (h2.settings.SettingCodes.MAX_CONCURRENT_STREAMS) == MAX_CONCURRENT_STREAMS

	def test_the_two_models_announce_web_sockets (self, http2_server):
		client = Http2Client (HTTP2_PORT)
		client.request ("GET", HELLO_PATH)
		client.wait ()
		client.close ()

		assert client.settings.get (h2.settings.SettingCodes.ENABLE_CONNECT_PROTOCOL) == 1

	def test_a_body_over_the_buffered_size (self, http2_server):
		client = Http2Client (HTTP2_PORT)
		stream_id = client.announce (ECHO_PATH, MAX_BUFFERED_SIZE + 1)
		response = client.wait ()[stream_id]
		client.close ()

		assert response.status == STATUS_TOO_LARGE, output (http2_server)

	def test_a_response_larger_than_the_output_of_its_stream (self, http2_server):
		response = http2_request ("GET", LARGE_PATH)

		assert response.status == STATUS_OK, output (http2_server)
		assert response.reset is None
		assert len (json.loads (response.body)["text"]) == LARGE_TEXT_SIZE

	def test_streams_of_one_connection (self, http2_server):
		before = stats ()

		client = Http2Client (HTTP2_PORT)
		streams = [client.request ("GET", HELLO_PATH) for _ in range (CONCURRENT_STREAMS)]
		streams.append (client.request ("POST", ECHO_PATH, ECHO_TEXT.encode ("utf-8")))
		responses = client.wait ()
		client.close ()

		assert all (responses[stream].status == STATUS_OK for stream in streams), output (http2_server)
		assert json.loads (responses[streams[-1]].body)["body"] == ECHO_TEXT

		after = stats ()
		assert after["n_connections"] == before["n_connections"] + 1
		assert after["n_streams"] == before["n_streams"] + len (streams)

	def test_streamed_response_with_trailers (self, http2_server):
		response = http2_request ("GET", TRAILERS_PATH)

		assert response.status == STATUS_OK, output (http2_server)
		assert response.body == b"".join (STREAM_PIECES)
		assert response.trailers[CHECKSUM_HEADER] == CHECKSUM_FORMAT.format (zlib.crc32 (response.body)).encode ("utf-8")
		assert response.trailers[STATUS_HEADER] == STATUS_VALUE
		assert b"x-checksum" in response.headers[b"trailer"].lower ()

	def test_http_1_1_on_the_same_port (self, http2_server):
		before = stats ()

		response = http1_get (HELLO_PATH)

		assert response.startswith (b"HTTP/1.1 200"), output (http2_server)
		assert json.loads (http1_body (response)) == HELLO_BODY

		# a request of HTTP/1.1 is not a stream
		assert stats ()["n_streams"] == before["n_streams"]

	def test_trailers_in_http_1_1 (self, http2_server):
		response = http1_get (TRAILERS_PATH)

		assert response.startswith (b"HTTP/1.1 200"), output (http2_server)
		assert b"Transfer-Encoding: chunked" in response

		# the last chunk is followed by the trailers and the empty line
		checksum = CHECKSUM_FORMAT.format (zlib.crc32 (b"".join (STREAM_PIECES))).encode ("utf-8")
		assert response.endswith (b"0\r\nX-Checksum: " + checksum + b"\r\nX-Stream-Status: " + STATUS_VALUE + b"\r\n\r\n")

	def test_stats_of_the_connections (self, http2_server):
		http2_request ("GET", HELLO_PATH)

		current = stats ()
		assert current["n_connections"] >= 1
		assert current["n_streams"] >= 1
		assert current["n_connection_errors"] == 0
		assert current["n_abuse_connections"] == 0

class TestPriority:

	# the less urgent one is asked first: without the priorities it would also be sent first
	@pytest.mark.parametrize ("path", [ENDPOINT_PATH, GROUP_PATH, RESPONSE_PATH])
	def test_the_most_urgent_response_is_sent_first (self, http2_server, path):
		# a client that stays open with a response to read keeps the server in its drain
		with closing (Http2Client (HTTP2_PORT)) as client:
			client.acknowledges = False

			# a large response takes the whole window of the connection, and the one of its stream
			large = client.responses[client.request ("GET", LARGE_PATH)]
			client.receive_until (lambda: len (large.body) == HTTP2_WINDOW_DEFAULT_SIZE)

			later = client.responses[client.request ("GET", LATER_PATH)]
			client.receive_until (lambda: later.status)
			urgent = client.responses[client.request ("GET", path)]
			client.receive_until (lambda: urgent.status)
			time.sleep (PRIORITY_WAIT_SECONDS)

			# there is only room for one of them
			size = int (urgent.headers[b"content-length"])
			client.window (size)
			client.receive_until (lambda: len (later.body) + len (urgent.body) == size)
			assert (len (later.body), len (urgent.body)) == (0, size), output (http2_server)

			client.window (size)
			client.receive_until (lambda: later.ended and urgent.ended)
			assert len (later.body) == size

	def test_the_priority_of_a_response_is_its_header (self, http2_server):
		assert http2_request ("GET", RESPONSE_PATH).headers[PRIORITY_HEADER] == PRIORITY_VALUE, output (http2_server)
		assert PRIORITY_HEADER not in http2_request ("GET", ENDPOINT_PATH).headers

class TestGoaway:

	def test_a_cerver_that_stops_sends_two (self):
		process = start (["python3", "-u", str (HTTP2_SCRIPT), str (HTTP1_PORT), HTTP2_ARGUMENT])

		try:
			assert wait_listening (process, HTTP1_PORT), output (process)

			client = Http2Client (HTTP1_PORT)
			client.request ("GET", HELLO_PATH)
			client.wait ()

		finally:
			code = stop (process)

		with closing (client.socket):
			assert code == 0, output (process)
			assert goaway_streams (client.rest ()) == GOAWAY_LAST_STREAMS, output (process)

	# cerver 2.3: its connections do not wait for the end of the stop delay
	def test_a_cerver_that_leaves_ends_its_connections_and_takes_new_ones (self):
		process = start (["python3", "-u", str (LEAVE_SCRIPT), LEAVE_MODE, str (HTTP1_PORT), str (LEAVE_MILLISECONDS), HTTP2_ARGUMENT])

		try:
			assert wait_listening (process, HTTP1_PORT), output (process)

			client = Http2Client (HTTP1_PORT)
			client.request ("GET", LEAVE_PLAIN_PATH)
			client.wait ()

			assert client.request ("GET", LEAVE_SLOW_PATH) == LEAVE_SLOW_STREAM
			time.sleep (LEAVE_SENT_SECONDS)

			sent = time.monotonic ()
			process.send_signal (signal.SIGTERM)

			# the cerver closes the connection
			with closing (client.socket):
				rest = client.rest ()

			ended = time.monotonic () - sent

			# a new one is taken in the delay, and it also ends after its request
			later = Http2Client (HTTP1_PORT)
			later.request ("GET", LEAVE_PLAIN_PATH)
			with closing (later.socket):
				later_rest = later.rest ()

			assert process.poll () is None, output (process)

		finally:
			code = stop (process)

		assert code == 0, output (process)
		assert goaway_streams (rest) == [HTTP2_STREAM_ID_MAX, LEAVE_SLOW_STREAM], output (process)
		assert json.loads (http2_body (rest)) == {"slow": True}
		assert ended < LEAVE_MILLISECONDS / 1000, output (process)
		assert goaway_streams (later_rest) == GOAWAY_LAST_STREAMS, output (process)
		assert json.loads (http2_body (later_rest)) == {"plain": True}

class TestBodyByPieces:

	def test_a_request_of_http_2 (self, http2_server):
		body = (LARGE_BODY_CHARACTER * LARGE_BODY_SIZE).encode ("utf-8")

		response = http2_request ("POST", UPLOAD_PATH, body)

		assert response.status == STATUS_OK, output (http2_server)
		result = json.loads (response.body)
		assert result["streaming"] and not result["body"]
		assert (result["version"], result["scheme"]) == (HTTP_PROTOCOL_VERSION_2, SCHEME)
		assert (result["length"], result["checksum"]) == (len (body), CHECKSUM_FORMAT.format (zlib.crc32 (body)))
		assert 0 < result["largest"] <= UPLOAD_PIECE_SIZE

	def test_a_body_over_the_buffered_size_of_http_2 (self, http2_server):
		body = UPLOAD_CHUNK * ((MAX_BUFFERED_SIZE // len (UPLOAD_CHUNK)) * 2)

		response = http2_request ("POST", UPLOAD_PATH, body)

		assert response.status == STATUS_OK, output (http2_server)
		result = json.loads (response.body)
		assert (result["length"], result["checksum"]) == (len (body), CHECKSUM_FORMAT.format (zlib.crc32 (body)))

	def test_a_client_of_http_2_that_leaves (self, http2_server):
		client = Http2Client (HTTP2_PORT)
		uploads = stats ()["uploads"]
		stream_id = client.announce (UPLOAD_PATH, len (UPLOAD_CHUNK))

		# the stream ends when its handler already reads, one that ends before does not get to it
		assert uploads_wait (uploads + 1), output (http2_server)
		client.reset (stream_id)

		assert upload_error () == {"type": "ConnectionResetError", "errno": "ECONNRESET"}, output (http2_server)
		client.close ()

	def test_a_request_of_http_2_with_a_trailer (self, http2_server):
		checksum = CHECKSUM_FORMAT.format (zlib.crc32 (UPLOAD_CHUNK))

		client = Http2Client (HTTP2_PORT)
		stream_id = client.upload (UPLOAD_PATH, UPLOAD_CHUNK, [("x-checksum", checksum)])
		response = client.wait ()[stream_id]
		client.close ()

		assert response.status == STATUS_OK, output (http2_server)
		result = json.loads (response.body)
		assert (result["length"], result["checksum"]) == (len (UPLOAD_CHUNK), checksum)
		assert (result["trailers"], result["trailer"], result["missing"]) == (1, checksum, True)

	def test_a_request_of_http_1_1_with_a_trailer (self, http2_server):
		chunks = [UPLOAD_CHUNK] * 8
		checksum = CHECKSUM_FORMAT.format (zlib.crc32 (b"".join (chunks)))

		response = e2e_raw (http1_chunked (UPLOAD_PATH, chunks, f"X-Checksum: {checksum}\r\n".encode ()), HTTP2_PORT)

		assert response.startswith (b"HTTP/1.1 200"), output (http2_server)
		result = json.loads (http1_body (response))
		assert result["version"] == HTTP_PROTOCOL_VERSION_1_1
		assert (result["length"], result["checksum"]) == (len (UPLOAD_CHUNK) * len (chunks), checksum)
		assert (result["trailers"], result["trailer"], result["missing"]) == (1, checksum, True)

	def test_a_request_without_a_body (self, http2_server):
		request = f"POST {UPLOAD_PATH} HTTP/1.1\r\nHost: {AUTHORITY}\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"

		response = e2e_raw (request.encode ("utf-8"), HTTP2_PORT)

		assert response.startswith (b"HTTP/1.1 200"), output (http2_server)
		result = json.loads (http1_body (response))
		assert (result["length"], result["largest"]) == (0, 0)

	def test_a_body_over_the_limit (self, http2_server):
		chunks = [UPLOAD_CHUNK] * ((UPLOAD_MAX_BODY_SIZE // len (UPLOAD_CHUNK)) + 1)

		response = e2e_raw (http1_chunked (UPLOAD_PATH, chunks), HTTP2_PORT)

		assert response.startswith (b"HTTP/1.1 413"), output (http2_server)
		assert upload_error () == {"type": "OSError", "errno": "EFBIG"}

	def test_a_client_that_leaves (self, http2_server):
		uploads = stats ()["uploads"]

		with socket.create_connection ((SERVER_ADDRESS, HTTP2_PORT), timeout=REQUEST_SECONDS) as client:
			client.sendall (http1_chunked (UPLOAD_PATH, [UPLOAD_CHUNK], end=False))

		assert upload_error () == {"type": "ConnectionResetError", "errno": "ECONNRESET"}, output (http2_server)
		assert stats ()["uploads"] == (uploads + 1)

class TestBodyByPiecesHttp1:

	# the event loops too, since cerver 2.1b-34
	def test_a_cerver_without_http_2 (self):
		process = start (["python3", "-u", str (HTTP2_SCRIPT), str (HTTP1_PORT), HTTP1_ARGUMENT])

		try:
			assert wait_listening (process, HTTP1_PORT), output (process)
			response = e2e_raw (http1_chunked (UPLOAD_PATH, [UPLOAD_CHUNK] * 2), HTTP1_PORT)

		finally:
			stop (process)

		assert response.startswith (b"HTTP/1.1 200"), output (process)
		result = json.loads (http1_body (response))
		assert (result["streaming"], result["body"]) == (True, False)
		assert (result["length"], result["checksum"]) == (
			len (UPLOAD_CHUNK) * 2, CHECKSUM_FORMAT.format (zlib.crc32 (UPLOAD_CHUNK * 2))
		)

@pytest.fixture (scope="class")
def http1_kept_server ():
	"""The server without HTTP/2, that keeps its connections."""
	process = start (
		["python3", "-u", str (HTTP2_SCRIPT), str (HTTP1_PORT), HTTP1_ARGUMENT], env=KEEP_ALIVE_ENVIRONMENT
	)

	try:
		assert wait_listening (process, HTTP1_PORT), output (process)

		yield process

	finally:
		stop (process)

class TestBodyByPiecesKeptHttp1:

	def test_a_connection_is_kept_after_its_whole_body (self, http1_kept_server):
		with closing (http.client.HTTPConnection (SERVER_ADDRESS, HTTP1_PORT, timeout=REQUEST_SECONDS)) as client:
			client.connect ()

			# it does not connect again when the server closed the connection
			client.auto_open = 0

			for _ in range (KEPT_REQUESTS):
				client.request ("POST", UPLOAD_PATH, body=UPLOAD_CHUNK)
				response = client.getresponse ()
				result = json.loads (response.read ())

				assert response.status == HTTPStatus.OK, output (http1_kept_server)
				assert (result["streaming"], result["length"]) == (True, len (UPLOAD_CHUNK))

	# what is left of a body in the connection would be read as the next request
	def test_a_connection_is_closed_after_a_body_that_was_not_read (self, http1_kept_server):
		head = f"POST {UPLOAD_IGNORED_PATH} HTTP/1.1\r\nHost: {AUTHORITY}\r\n"
		length = f"Content-Length: {len (UPLOAD_CHUNK)}\r\n\r\n"

		# it reads until the server closes the connection
		response = e2e_raw ((head + length).encode ("utf-8") + UPLOAD_CHUNK, HTTP1_PORT)

		assert response.startswith (b"HTTP/1.1 200"), output (http1_kept_server)
		assert CONNECTION_CLOSE in response.lower ()

class TestResults:

	def test_the_data_and_the_rows_of_the_handlers (self):
		def create (port: int) -> int:
			service = http_cerver_configuration ("results", port=port)
			cerver_set_handler_type (service, handler_type ())

			http_cerver = http_cerver_get (service)
			assert http_cerver_set_http2 (http_cerver, True) == 0

			group = http_group (http_cerver, "api")

			@group.get ("data")
			@http_json
			def data_handler (http_receive, request):
				return HttpResult ({"msg": "Hello!"}, headers={"X-Trace": "one"})

			@group.get ("fails")
			@http_json
			def fails_handler (http_receive, request):
				raise RuntimeError ("private")

			@group.get ("rows")
			def rows_handler (http_receive, request):
				http_response_csv_send (http_receive, [["one", 1], ["two", 2]], "rows.csv")

			return service

		with HttpTestClient (create) as test_client:
			client = Http2Client (test_client.port)
			data, fails, rows = [client.request ("GET", f"/api/{name}") for name in ("data", "fails", "rows")]
			responses = client.wait ()
			client.close ()

		assert (responses[data].status, json.loads (responses[data].body)) == (STATUS_OK, {"msg": "Hello!"})
		assert responses[data].headers[b"x-trace"] == b"one"
		assert (responses[fails].status, json.loads (responses[fails].body)) == (b"500", {"error": "Internal error!"})
		assert (responses[rows].status, responses[rows].reset) == (STATUS_OK, None)
		assert responses[rows].body.endswith (b"one,1\r\ntwo,2\r\n")

class TestProtections:

	def test_a_stream_that_fails_and_a_client_over_its_rate (self):
		def create (port: int) -> int:
			service = http_cerver_configuration ("protections", port=port)
			cerver_set_handler_type (service, handler_type ())

			http_cerver = http_cerver_get (service)
			assert http_cerver_set_http2 (http_cerver, True) == 0

			limiter = http_cerver_limiter_create (http_cerver, b"one")
			http_limiter_set_rate (limiter, 1, LIMITER_MILLISECONDS, 1)

			group = http_group (http_cerver, "api")

			def pieces ():
				yield b"x" * CUT_SIZE
				raise RuntimeError ("private")

			@group.get ("cut")
			@http_json
			def cut_handler (http_receive, request):
				http_response_stream_send (http_receive, pieces ())

			@group.get ("limited", limiter=limiter)
			@http_json
			def limited_handler (http_receive, request):
				return "ok"

			return service

		with HttpTestClient (create) as test_client:
			client = Http2Client (test_client.port)

			# only the streams end, so the connection still takes the next request
			responses = []
			for name in ("cut", "limited", "limited"):
				stream = client.request ("GET", f"/api/{name}")
				responses.append (client.wait ()[stream])

			client.close ()

		cut, taken, rejected = responses
		assert (cut.status, cut.reset) == (STATUS_OK, h2.errors.ErrorCodes.INTERNAL_ERROR)
		assert (taken.status, rejected.status) == (STATUS_OK, b"429")

class TestOnce:

	def test_a_request_runs_once_in_its_streams (self):
		"""The streams of a connection with the same Idempotency-Key get the response of the first one."""
		runs = []

		def create (port: int) -> int:
			service = http_cerver_configuration ("once", port=port)
			cerver_set_handler_type (service, handler_type ())

			http_cerver = http_cerver_get (service)
			assert http_cerver_set_http2 (http_cerver, True) == 0

			api = http_group (http_cerver, "api")
			once = HttpJson (once=HttpIdempotency (HttpIdempotencyMemoryStore (), scope=lambda request: "ana"))

			def item_create (http_receive, request):
				runs.append (1)

				return HttpResult ({"run": len (runs)}, 201)

			api.post ("/items") (once (item_create))
			api.post ("/pieces", body_streaming=True) (once (item_create))

			return service

		def sent (path: str, body: bytes, key: str) -> tuple:
			stream = client.request ("POST", path, body, [("content-type", "application/json"), ("idempotency-key", key)])
			response = client.wait ()[stream]

			return response.status, json.loads (response.body)

		with HttpTestClient (create) as test_client:
			client = Http2Client (test_client.port)

			whole = [sent ("/api/items", body, "whole") for body in (b'{"a": 1}', b'{"a": 1}', b'{"a": 2}')]
			pieces = [sent ("/api/pieces", body, "pieces") for body in (b'{"a": 1}', b'{"a": 1}', b'{"a": 10}')]

			client.close ()

		assert whole[:2] == [(b"201", {"run": 1})] * 2
		assert pieces[:2] == [(b"201", {"run": 2})] * 2
		assert (whole[2][0], pieces[2][0], len (runs)) == (b"422", b"422", 2)

class TestMcp:

	def test_the_names_of_the_headers_are_in_lowercase (self):
		"""The Origin and the headers of the protocol are read in HTTP/2, where every name is in lowercase."""
		def create (port: int) -> int:
			service = http_cerver_configuration ("mcp", port=port)
			cerver_set_handler_type (service, handler_type ())

			http_cerver = http_cerver_get (service)
			assert http_cerver_set_http2 (http_cerver, True) == 0

			mcp = HttpMcp ("names", version="1.0")

			@mcp.tool ("name", description="Returns a name")
			def tool_name (caller, values: dict) -> dict:
				return {"name": caller}

			mcp.mount (http_group (http_cerver, "api"), "/mcp", authenticate=lambda request: "ana", origins=["app.example.com"])

			pieces = http_group (http_cerver, "pieces")
			http_group_set_body_streaming (pieces.group, True)
			mcp.mount (pieces, "/mcp", authenticate=lambda request: "ana")

			return service

		meta = {"io.modelcontextprotocol/protocolVersion": MCP_VERSION, "io.modelcontextprotocol/clientCapabilities": {}}
		body = json.dumps ({
			"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "name", "arguments": {}, "_meta": meta}
		}).encode ("utf-8")

		with HttpTestClient (create) as test_client:
			client = Http2Client (test_client.port)

			responses = []
			for name, origin in (("name", "https://app.example.com"), ("other", "https://app.example.com"), ("name", "https://other.example.com")):
				stream = client.request ("POST", "/api/mcp", body, [
					("content-type", "application/json"), ("origin", origin),
					("mcp-protocol-version", MCP_VERSION), ("mcp-method", "tools/call"), ("mcp-name", name)
				])
				responses.append (client.wait ()[stream])

			# an Origin that is repeated is not one of the list, also when both are
			stream = client.request ("POST", "/api/mcp", body, [
				("content-type", "application/json"), ("origin", "https://app.example.com"), ("origin", "https://app.example.com"),
				("mcp-protocol-version", MCP_VERSION), ("mcp-method", "tools/call"), ("mcp-name", "name")
			])
			repeated = client.wait ()[stream]

			# a group that reads its bodies by pieces gives the whole one to the server
			stream = client.request ("POST", "/pieces/mcp", body, [
				("content-type", "application/json"),
				("mcp-protocol-version", MCP_VERSION), ("mcp-method", "tools/call"), ("mcp-name", "name")
			])
			pieces = client.wait ()[stream]

			client.close ()

		called, mismatch, foreign = responses
		assert (pieces.status, json.loads (pieces.body)["result"]["structuredContent"]) == (STATUS_OK, {"name": "ana"})
		assert (called.status, json.loads (called.body)["result"]["structuredContent"]) == (STATUS_OK, {"name": "ana"})
		assert (mismatch.status, json.loads (mismatch.body)["error"]["code"]) == (b"400", -32020)
		assert (foreign.status, repeated.status) == (b"403", b"403")

	def test_a_body_that_never_fits_is_rejected_before_the_authentication (self):
		asked = []

		def authenticate (request: int) -> None:
			asked.append (request)

		def create (port: int) -> int:
			service = http_cerver_configuration ("mcp", port=port)
			cerver_set_handler_type (service, handler_type ())

			http_cerver = http_cerver_get (service)
			assert http_cerver_set_http2 (http_cerver, True) == 0

			# each character has up to 4 bytes
			HttpMcp ("few", version="1.0", body_max=8).mount (http_group (http_cerver, "api"), "/few", authenticate=authenticate)

			return service

		with HttpTestClient (create) as test_client:
			client = Http2Client (test_client.port)

			statuses = []
			for size in (33, 32):
				stream = client.request ("POST", "/api/few", b"x" * size, [("content-type", "application/json")])
				statuses.append (client.wait ()[stream].status)

			# without a content-length, the limit is the one of the bytes that arrive
			for size in (33, 32):
				stream = client.upload ("/api/few", b"x" * size, [("x-end", "1")])
				statuses.append (client.wait ()[stream].status)

			client.close ()

		assert statuses == [b"413", b"401"] * 2
		assert len (asked) == 2

class TestStreamOutput:

	@pytest.mark.skipif (os.environ.get (HANDLER_VARIABLE) != HANDLER_EVENTS, reason="only the event loops keep the output")
	@pytest.mark.parametrize ("max_stream_output", [1 << 14, 1 << 17])
	def test_a_handler_waits_when_its_stream_is_full (self, max_stream_output):
		written = []

		def create (port: int) -> int:
			service = http_cerver_configuration ("output", port=port)
			cerver_set_handler_type (service, handler_type ())

			http_cerver = http_cerver_get (service)

			settings = http2_settings ()
			settings.max_stream_output = max_stream_output
			assert http_cerver_set_http2 (http_cerver, True) == 0
			assert http_cerver_set_http2_settings (http_cerver, settings) == 0

			@http_group (http_cerver, "api").get ("output")
			def output_handler (http_receive, request):
				response = http_response_create (STATUS_OK_CODE, None, 0)
				http_response_stream_begin (http_receive, response)
				http_response_delete (response)

				for _ in range (OUTPUT_PIECES):
					if (http_response_stream_write (http_receive, OUTPUT_PIECE, len (OUTPUT_PIECE))):
						break

					written.append (len (OUTPUT_PIECE))

				http_response_stream_end (http_receive)

			return service

		with HttpTestClient (create) as test_client:
			client = Http2Client (test_client.port)
			client.acknowledges = False
			stream_id = client.request ("GET", "/api/output")

			# what the window of the client takes, and then what waits in the stream
			client.receive_until (lambda: len (client.responses[stream_id].body) == HTTP2_DEFAULT_WINDOW)

			before = -1
			while (len (written) != before):
				before = len (written)
				time.sleep (OUTPUT_SETTLE_SECONDS)

			waiting = sum (written) - HTTP2_DEFAULT_WINDOW
			assert (max_stream_output - 2 * len (OUTPUT_PIECE)) <= waiting <= max_stream_output

			client.window (OUTPUT_PIECES * len (OUTPUT_PIECE))
			client.window (OUTPUT_PIECES * len (OUTPUT_PIECE), stream_id)

			assert client.wait ()[stream_id].body == OUTPUT_PIECE * OUTPUT_PIECES
			client.close ()

class TestHttp2Poll:

	def test_a_cerver_with_poll_does_not_start (self):
		environment = {HANDLER_VARIABLE: HANDLER_POLL}
		process = start (["python3", "-u", str (HTTP2_SCRIPT), str (HTTP1_PORT), HTTP2_ARGUMENT], env=environment)

		try:
			code = process.wait (timeout=FAILED_START_SECONDS)

		finally:
			stop (process)

		assert code != 0, output (process)
		assert not port_is_open (HTTP1_PORT)

	# HTTP/2 is the reason why the one above does not start
	def test_a_cerver_with_poll_starts_without_http2 (self):
		environment = {HANDLER_VARIABLE: HANDLER_POLL}
		process = start (["python3", "-u", str (HTTP2_SCRIPT), str (HTTP1_PORT), HTTP1_ARGUMENT], env=environment)

		try:
			assert wait_listening (process, HTTP1_PORT), output (process)

		finally:
			stop (process)

class TestHttp1:

	def test_the_same_server_without_http2_starts (self):
		process = start (["python3", "-u", str (HTTP2_SCRIPT), str (HTTP1_PORT), HTTP1_ARGUMENT])

		try:
			assert wait_listening (process, HTTP1_PORT), output (process)

			response = http1_get (HELLO_PATH, HTTP1_PORT)
			assert response.startswith (b"HTTP/1.1 200"), output (process)
			assert json.loads (http1_body (response)) == HELLO_BODY

			# the preface of HTTP/2 is a request of HTTP/2.0, a 505 of HTTP/1.1
			assert e2e_raw (HTTP2_PREFACE, HTTP1_PORT).startswith (b"HTTP/1.1 505")

		finally:
			code = stop (process)

		assert code == 0, output (process)
