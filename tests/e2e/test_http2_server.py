"""HTTP/2 end to end (cerver 2.1b-26): the server of e2e/http2.py, that serves HTTP/2 with prior knowledge and
HTTP/1.1 on the same port, with a client of the h2 package of Python over a plain socket.

The tier runs it with threads, where cerver serves HTTP/2, and with event loops, where a cerver that was asked for
HTTP/2 does not start: the server exits with an error before it listens.
"""

import json
import os
import socket
import pytest
import zlib
from pathlib import Path

import h2.config
import h2.connection
import h2.events
import h2.settings

from e2e.conftest import SERVER_ADDRESS, REQUEST_SECONDS, RESPONSE_SIZE
from e2e.conftest import e2e_raw, output, port_is_open, start, stop, wait_listening

pytestmark = [pytest.mark.e2e]

HTTP2_SCRIPT = Path (__file__).parent / "http2.py"

HTTP2_PORT = 8086

# the argument of e2e/http2.py for the same server without HTTP/2, and its port
HTTP1_ARGUMENT = "http1"
HTTP2_ARGUMENT = "http2"
HTTP1_PORT = 8085

HTTP2_PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"

HANDLER_VARIABLE = "CERVER_TEST_HANDLER"
HANDLER_EVENTS = "events"

# the seconds that the server of an event loop has to fail its start
FAILED_START_SECONDS = 16

AUTHORITY = "localhost"
SCHEME = "http"

HELLO_PATH = "/api/h2/hello"
ECHO_PATH = "/api/h2/echo"
TRAILERS_PATH = "/api/h2/trailers"
STATS_PATH = "/api/h2/stats"
MISSING_PATH = "/api/h2/missing"

HELLO_BODY = {"msg": "Hello from HTTP/2!"}

ECHO_TEXT = "ñandú, añejo y café"

# a body larger than a frame of the default size, in more than one DATA frame
LARGE_BODY_SIZE = 1 << 15
LARGE_BODY_CHARACTER = "x"

# the streams sent at once in one connection
CONCURRENT_STREAMS = 8

# the max_concurrent_streams of the settings of e2e/http2.py
MAX_CONCURRENT_STREAMS = 32

STATUS_OK = b"200"
STATUS_NOT_FOUND = b"404"

# the pieces and the trailers of e2e/http2.py
STREAM_PIECES = [b"first piece\n", b"second piece\n", b"last piece\n"]
CHECKSUM_HEADER = b"x-checksum"
STATUS_HEADER = b"x-stream-status"
STATUS_VALUE = b"complete"
CHECKSUM_FORMAT = "{:08x}"

def _events () -> bool:
	return os.environ.get (HANDLER_VARIABLE) == HANDLER_EVENTS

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

		self.connection.initiate_connection ()
		self._flush ()

	def _flush (self) -> None:
		self.socket.sendall (self.connection.data_to_send ())

	def _data (self, stream_id: int, body: bytes) -> None:
		"""Sends a body in DATA frames of the size that the cerver takes, the last one ends the stream."""
		size = self.connection.max_outbound_frame_size
		pieces = [body[start:start + size] for start in range (0, len (body), size)] or [b""]

		for position, piece in enumerate (pieces):
			self.connection.send_data (stream_id, piece, end_stream=(position == (len (pieces) - 1)))

	def request (self, method: str, path: str, body: bytes | None = None, headers: list | None = None) -> int:
		stream_id = self.connection.get_next_available_stream_id ()

		fields = [(":method", method), (":scheme", SCHEME), (":authority", AUTHORITY), (":path", path)]
		fields += (headers or [])
		if (body is not None):
			fields.append (("content-length", str (len (body))))

		self.connection.send_headers (stream_id, fields, end_stream=(body is None))
		if (body is not None):
			self._data (stream_id, body)

		self._flush ()
		self.responses[stream_id] = Http2Response ()

		return stream_id

	def _event (self, event) -> None:
		response = self.responses.get (getattr (event, "stream_id", None))

		if (isinstance (event, h2.events.ResponseReceived)):
			response.headers = dict (event.headers)

		elif (isinstance (event, h2.events.DataReceived)):
			response.body += event.data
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

	def wait (self) -> dict:
		"""Reads until every stream ended, returns the responses by their stream."""
		while (not all (response.ended for response in self.responses.values ())):
			data = self.socket.recv (RESPONSE_SIZE)
			assert data, "the cerver closed the connection"

			for event in self.connection.receive_data (data):
				self._event (event)

			self._flush ()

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

def stats () -> dict:
	"""The stats of HTTP/2 of the cerver, asked with HTTP/1.1 so they do not count."""
	return json.loads (http1_body (http1_get (STATS_PATH)))

@pytest.fixture (scope="module")
def http2_server ():
	if (_events ()):
		pytest.skip ("a cerver with event loops does not serve HTTP/2, test_an_event_loop_does_not_start checks it")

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

class TestHttp2Events:

	def test_an_event_loop_does_not_start (self):
		if (not _events ()):
			pytest.skip ("only a cerver with event loops refuses HTTP/2")

		process = start (["python3", "-u", str (HTTP2_SCRIPT), str (HTTP2_PORT), HTTP2_ARGUMENT])

		try:
			code = process.wait (timeout=FAILED_START_SECONDS)

		finally:
			stop (process)

		assert code != 0, output (process)
		assert not port_is_open (HTTP2_PORT)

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
