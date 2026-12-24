"""The client of HTTP requests end to end (cerver 2.1b-28), from Python against the servers of e2e/http2.py: HTTP/1.1,
HTTP/2 with prior knowledge and with ALPN, its redirects, its errors, its pool, and the WebSocket of a client over a
stream of HTTP/2.

The two servers run in the two models, that open WebSockets over HTTP/2 (the event loops since cerver 2.1b-33).
"""

import json
import pytest
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer
from pathlib import Path

from cerver.http import HTTP_REQUEST_CLIENT_ERROR_CONNECT, HTTP_REQUEST_CLIENT_ERROR_NONE
from cerver.http import HTTP_REQUEST_CLIENT_ERROR_RECEIVE
from cerver.http import HTTP_REQUEST_CLIENT_ERROR_REDIRECTS, HTTP_REQUEST_CLIENT_ERROR_TIMEOUT
from cerver.http import HTTP_REQUEST_CLIENT_ERROR_TLS, HTTP_REQUEST_CLIENT_ERROR_TOO_LARGE
from cerver.http import HTTP_REQUEST_CLIENT_HTTP2_NEVER
from cerver.http import HTTP_REQUEST_CLIENT_HTTP2_PRIOR_KNOWLEDGE
from cerver.http import HTTP_REQUEST_CLIENT_PROTOCOL_HTTP1, HTTP_REQUEST_CLIENT_PROTOCOL_HTTP2
from cerver.http import REQUEST_METHOD_GET, REQUEST_METHOD_POST
from cerver.http import http_request_client_create, http_request_client_delete
from cerver.http import http_request_client_request_delete, http_request_client_response_delete
from cerver.http import http_request_client_response_header, http_request_client_response_protocol
from cerver.http import http_request_client_response_status, http_request_client_response_url
from cerver.http import http_request_client_set_http2, http_request_client_set_max_body_size
from cerver.http import http_request_client_set_pool, http_request_client_set_redirects
from cerver.http import http_request_client_set_timeouts, http_request_client_set_tls
from cerver.http import http_request_client_set_unclean_close
from cerver.http import request_client_body, request_client_request, request_client_send
from cerver.http import websockets as ws
from cerver.tls import tls_settings_create
from cerver.tls import tls_settings_set_ca

from e2e.conftest import SERVER_ADDRESS
from e2e.conftest import output, port_is_open, start, stop, wait_listening

pytestmark = [pytest.mark.e2e]

SCRIPT = Path (__file__).parent / "http2.py"

HTTP1_ARGUMENT = "http1"
HTTP2_ARGUMENT = "http2"
HTTP1_PORT = 8083
HTTP2_PORT = 8084
TLS_PORT = 8081

# nothing listens in it
CLOSED_PORT = 8082

HELLO_PATH = "/api/h2/hello"
ECHO_PATH = "/api/h2/echo"
MOVED_PATH = "/api/h2/moved"
LOOP_PATH = "/api/h2/loop"
MISSING_PATH = "/api/h2/missing"
STATS_PATH = "/api/h2/stats"
SOCKET_PATH = "/ws/echo"

HELLO_BODY = {"msg": "Hello from HTTP/2!"}

ECHO_TEXT = "ñandú, añejo y café"

# a body in more than one frame of DATA
LARGE_BODY = "x" * (1 << 15)

SMALL_BODY_SIZE = 4

# a response without its length ends with its connection
UNSIZED_BODY = b"the body ends with its connection"
UNSIZED_RESPONSE = b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n" + UNSIZED_BODY
REQUEST_END = b"\r\n\r\n"

SERIAL_REQUESTS = 4

LOOP_REDIRECTS = 4

POOL_SIZE = 1
POOL_IDLE_TIMEOUT = 16000

# milliseconds
CONNECT_TIMEOUT = 4000
REQUEST_TIMEOUT = 200

# less than the timeout of a request by default
REQUEST_TIMEOUT_MAX_SECONDS = 8

CONCURRENT_THREADS = 4
CONCURRENT_REQUESTS = 32

TIMEOUT_SECONDS = 16

SOCKET_READ_SIZE = 4096

def _url (port: int, path: str, scheme: str = "http") -> str:
	return f"{scheme}://{SERVER_ADDRESS}:{port}{path}"

class ClientResponse:

	def __init__ (self, response, error: int):
		self.error = error
		self.status = http_request_client_response_status (response)
		self.protocol = http_request_client_response_protocol (response)
		self.content_type = http_request_client_response_header (response, b"content-type")
		self.url = http_request_client_response_url (response)
		self.body = request_client_body (response) if (response) else b""

def _send (client, method: int, url: str, headers: dict | None = None, body: str | None = None) -> ClientResponse:
	request = request_client_request (method, url, headers, body)
	assert request

	response, error = request_client_send (client, request)
	result = ClientResponse (response, error)

	http_request_client_response_delete (response)
	http_request_client_request_delete (request)

	return result

def _stats () -> dict:
	"""The stats of HTTP/2 of the server, in a request of HTTP/1.1 that does not count in them."""
	client = http_request_client_create ()
	response = _send (client, REQUEST_METHOD_GET, _url (HTTP2_PORT, STATS_PATH))
	http_request_client_delete (client)

	assert response.protocol == HTTP_REQUEST_CLIENT_PROTOCOL_HTTP1

	return json.loads (response.body)

def _server (port: int, arguments: list):
	process = start (["python3", "-u", str (SCRIPT), str (port)] + arguments)

	if (not wait_listening (process, port)):
		stop (process)
		pytest.fail (f"the server did not listen:\n{output (process)}")

	return process

def _server_end (process) -> None:
	code = stop (process)

	assert code == 0, f"the server exited {code}:\n{output (process)}"

@pytest.fixture (scope="module")
def http1_server ():
	process = _server (HTTP1_PORT, [HTTP1_ARGUMENT])

	yield process

	_server_end (process)

@pytest.fixture (scope="module")
def http2_server ():
	process = _server (HTTP2_PORT, [HTTP2_ARGUMENT])

	yield process

	_server_end (process)

@pytest.fixture (scope="module")
def tls_server (certificate):
	process = _server (TLS_PORT, [HTTP2_ARGUMENT] + [str (path) for path in certificate])

	yield process

	_server_end (process)

class KeptConnections (BaseHTTPRequestHandler):
	"""Keeps its connections, and counts them in its server."""

	protocol_version = "HTTP/1.1"

	def setup (self):
		super ().setup ()
		self.server.connections.append (self.client_address)

	def do_GET (self):
		self.send_response (200)
		self.send_header ("Content-Length", "0")
		self.end_headers ()

	def log_message (self, *_):
		pass

@pytest.fixture
def kept_server ():
	with ThreadingHTTPServer ((SERVER_ADDRESS, 0), KeptConnections) as server:
		server.daemon_threads = True
		server.connections = []

		thread = threading.Thread (target=server.serve_forever)
		thread.start ()

		yield server

		server.shutdown ()
		thread.join ()

def _unsized_response_send (listener, context, notify: bool) -> None:
	"""Answers one request over TLS without the length of the body, and closes with or without a close_notify."""
	connection, _ = listener.accept ()

	with context.wrap_socket (connection, server_side=True) as stream:
		stream.settimeout (TIMEOUT_SECONDS)

		request = b""
		while (REQUEST_END not in request):
			chunk = stream.recv (SOCKET_READ_SIZE)

			# the client left without its request, the test fails with its response
			if (not chunk):
				return

			request += chunk

		stream.sendall (UNSIZED_RESPONSE)

		if (notify):
			# the client can close its side without its own close_notify
			with suppress (OSError):
				stream.unwrap ()

@pytest.fixture
def unsized_port (certificate, request):
	"""A port of TLS that sends one response without its length; its param tells if it sends the close_notify."""
	context = ssl.SSLContext (ssl.PROTOCOL_TLS_SERVER)
	context.load_cert_chain (*certificate)

	with socket.create_server ((SERVER_ADDRESS, 0)) as listener:
		listener.settimeout (TIMEOUT_SECONDS)

		thread = threading.Thread (
			target=_unsized_response_send, args=(listener, context, request.param), daemon=True
		)
		thread.start ()

		yield listener.getsockname ()[1]

		thread.join (TIMEOUT_SECONDS)

@pytest.fixture
def silent_port ():
	"""A port that takes connections and never answers."""
	with socket.create_server ((SERVER_ADDRESS, 0)) as listener:
		yield listener.getsockname ()[1]

@pytest.fixture
def client ():
	client = http_request_client_create ()
	assert client

	yield client

	http_request_client_delete (client)

@pytest.fixture
def http2_client (client):
	http_request_client_set_http2 (client, HTTP_REQUEST_CLIENT_HTTP2_PRIOR_KNOWLEDGE)

	return client

class TestHttp1:

	def test_get (self, http1_server, client):
		response = _send (client, REQUEST_METHOD_GET, _url (HTTP1_PORT, HELLO_PATH))

		assert response.error == HTTP_REQUEST_CLIENT_ERROR_NONE, output (http1_server)
		assert response.status == 200
		assert response.protocol == HTTP_REQUEST_CLIENT_PROTOCOL_HTTP1
		assert response.content_type.startswith (b"application/json")
		assert response.url == _url (HTTP1_PORT, HELLO_PATH).encode ()
		assert json.loads (response.body) == HELLO_BODY

	@pytest.mark.parametrize ("text", [ECHO_TEXT, LARGE_BODY], ids=["utf-8", "large"])
	def test_post (self, http1_server, client, text):
		headers = {"Content-Type": "text/plain"}
		response = _send (client, REQUEST_METHOD_POST, _url (HTTP1_PORT, ECHO_PATH), headers, text)

		assert response.status == 200, output (http1_server)
		assert json.loads (response.body) == {"body": text, "length": len (text.encode ("utf-8"))}

	def test_status_of_an_error (self, http1_server, client):
		assert _send (client, REQUEST_METHOD_GET, _url (HTTP1_PORT, MISSING_PATH)).status == 404

	def test_redirect_that_is_not_followed (self, http1_server, client):
		response = _send (client, REQUEST_METHOD_GET, _url (HTTP1_PORT, MOVED_PATH))

		assert response.error == HTTP_REQUEST_CLIENT_ERROR_NONE
		assert response.status == 302

	def test_redirect_that_is_followed (self, http1_server, client):
		http_request_client_set_redirects (client, 1)
		response = _send (client, REQUEST_METHOD_GET, _url (HTTP1_PORT, MOVED_PATH))

		assert response.status == 200
		assert response.url == _url (HTTP1_PORT, HELLO_PATH).encode ()
		assert json.loads (response.body) == HELLO_BODY

	def test_redirects_over_their_limit (self, http1_server, client):
		http_request_client_set_redirects (client, LOOP_REDIRECTS)
		response = _send (client, REQUEST_METHOD_GET, _url (HTTP1_PORT, LOOP_PATH))

		assert response.error == HTTP_REQUEST_CLIENT_ERROR_REDIRECTS, output (http1_server)
		assert response.status == 0

	def test_server_that_does_not_answer (self, silent_port, client):
		http_request_client_set_timeouts (client, CONNECT_TIMEOUT, REQUEST_TIMEOUT)

		start_time = time.monotonic ()
		response = _send (client, REQUEST_METHOD_GET, _url (silent_port, HELLO_PATH))
		elapsed = time.monotonic () - start_time

		assert response.error == HTTP_REQUEST_CLIENT_ERROR_TIMEOUT
		assert response.status == 0
		assert elapsed < REQUEST_TIMEOUT_MAX_SECONDS

	@pytest.mark.parametrize ("size, connections", [(POOL_SIZE, 1), (0, SERIAL_REQUESTS)], ids=["kept", "closed"])
	def test_connections_of_the_pool (self, kept_server, client, size, connections):
		http_request_client_set_pool (client, size, POOL_IDLE_TIMEOUT)

		for _ in range (SERIAL_REQUESTS):
			assert _send (client, REQUEST_METHOD_GET, _url (kept_server.server_port, HELLO_PATH)).status == 200

		assert len (kept_server.connections) == connections

	def test_body_larger_than_its_limit (self, http1_server, client):
		http_request_client_set_max_body_size (client, SMALL_BODY_SIZE)
		response = _send (client, REQUEST_METHOD_GET, _url (HTTP1_PORT, HELLO_PATH))

		assert response.error == HTTP_REQUEST_CLIENT_ERROR_TOO_LARGE
		assert response.status == 0

	def test_port_that_is_closed (self, client):
		assert not port_is_open (CLOSED_PORT)

		response = _send (client, REQUEST_METHOD_GET, _url (CLOSED_PORT, HELLO_PATH))
		assert response.error == HTTP_REQUEST_CLIENT_ERROR_CONNECT

	def test_requests_of_many_threads (self, http1_server, client):
		def _hello (_):
			return _send (client, REQUEST_METHOD_GET, _url (HTTP1_PORT, HELLO_PATH)).status

		with ThreadPoolExecutor (CONCURRENT_THREADS) as executor:
			assert list (executor.map (_hello, range (CONCURRENT_REQUESTS))) == [200] * CONCURRENT_REQUESTS

class TestTls:

	def _trust (self, client, certificate) -> None:
		settings = tls_settings_create ()
		assert tls_settings_set_ca (settings, str (certificate[0]).encode (), None) == 0
		assert http_request_client_set_tls (client, settings) == 0

	def test_alpn_chooses_the_protocol_of_the_server (self, tls_server, certificate, client):
		self._trust (client, certificate)
		response = _send (client, REQUEST_METHOD_GET, _url (TLS_PORT, HELLO_PATH, "https"))

		assert response.error == HTTP_REQUEST_CLIENT_ERROR_NONE, output (tls_server)
		assert response.status == 200
		assert response.protocol == HTTP_REQUEST_CLIENT_PROTOCOL_HTTP2
		assert json.loads (response.body) == HELLO_BODY

	def test_client_that_never_uses_http2 (self, tls_server, certificate, client):
		http_request_client_set_http2 (client, HTTP_REQUEST_CLIENT_HTTP2_NEVER)
		self._trust (client, certificate)
		response = _send (client, REQUEST_METHOD_GET, _url (TLS_PORT, HELLO_PATH, "https"))

		assert response.status == 200, output (tls_server)
		assert response.protocol == HTTP_REQUEST_CLIENT_PROTOCOL_HTTP1

	def test_certificate_that_is_not_trusted (self, tls_server, client):
		response = _send (client, REQUEST_METHOD_GET, _url (TLS_PORT, HELLO_PATH, "https"))

		assert response.error == HTTP_REQUEST_CLIENT_ERROR_TLS, output (tls_server)
		assert response.status == 0

	@pytest.mark.parametrize ("unsized_port, tolerated, error, body", [
		(True, None, HTTP_REQUEST_CLIENT_ERROR_NONE, UNSIZED_BODY),
		(False, None, HTTP_REQUEST_CLIENT_ERROR_RECEIVE, b""),
		(False, False, HTTP_REQUEST_CLIENT_ERROR_RECEIVE, b""),
		(False, True, HTTP_REQUEST_CLIENT_ERROR_NONE, UNSIZED_BODY)
	], ids=["notified", "default", "strict", "tolerated"], indirect=["unsized_port"])
	def test_body_that_ends_with_its_connection (self, unsized_port, certificate, client, tolerated, error, body):
		self._trust (client, certificate)
		if (tolerated is not None):
			http_request_client_set_unclean_close (client, tolerated)

		response = _send (client, REQUEST_METHOD_GET, _url (unsized_port, HELLO_PATH, "https"))

		assert (response.error, response.body) == (error, body)

class TestHttp2:

	def test_get (self, http2_server, http2_client):
		response = _send (http2_client, REQUEST_METHOD_GET, _url (HTTP2_PORT, HELLO_PATH))

		assert response.error == HTTP_REQUEST_CLIENT_ERROR_NONE, output (http2_server)
		assert response.status == 200
		assert response.protocol == HTTP_REQUEST_CLIENT_PROTOCOL_HTTP2
		assert json.loads (response.body) == HELLO_BODY

	@pytest.mark.parametrize ("text", [ECHO_TEXT, LARGE_BODY], ids=["utf-8", "large"])
	def test_post (self, http2_server, http2_client, text):
		response = _send (http2_client, REQUEST_METHOD_POST, _url (HTTP2_PORT, ECHO_PATH), None, text)

		assert response.status == 200, output (http2_server)
		assert json.loads (response.body) == {"body": text, "length": len (text.encode ("utf-8"))}

	def test_requests_share_the_connection_of_the_pool (self, http2_server, http2_client):
		before = _stats ()

		for _ in range (SERIAL_REQUESTS):
			assert _send (http2_client, REQUEST_METHOD_GET, _url (HTTP2_PORT, HELLO_PATH)).status == 200

		after = _stats ()
		assert after["n_connections"] == before["n_connections"] + 1, output (http2_server)
		assert after["n_streams"] == before["n_streams"] + SERIAL_REQUESTS

	def test_the_same_server_in_http_1_1 (self, http2_server, client):
		response = _send (client, REQUEST_METHOD_GET, _url (HTTP2_PORT, HELLO_PATH))

		assert response.status == 200
		assert response.protocol == HTTP_REQUEST_CLIENT_PROTOCOL_HTTP1

class TestWebSocketHttp2:

	def test_echo_over_a_stream (self, http2_server):
		received = []
		event = threading.Event ()

		def on_message (web_socket, opcode, data):
			received.append ((opcode, data))
			event.set ()

		before = _stats ()

		client = ws.http_web_socket_client_create ()
		assert ws.http_web_socket_client_set_url (client, _url (HTTP2_PORT, SOCKET_PATH, "ws").encode ()) == 0
		ws.http_web_socket_client_set_http2 (client, True)
		ws.http_web_socket_client_set_handlers (client, ws.web_socket_handlers (on_message=on_message))

		assert ws.http_web_socket_client_connect (client) == 0, output (http2_server)

		text = ECHO_TEXT.encode ("utf-8")
		assert ws.http_web_socket_client_send_text (client, text, len (text)) == ws.HTTP_WEB_SOCKET_SEND_QUEUED
		assert event.wait (TIMEOUT_SECONDS), output (http2_server)
		assert received == [(ws.HTTP_WEB_SOCKET_OPCODE_TEXT, text)]

		after = _stats ()
		assert after["n_connections"] == before["n_connections"] + 1, output (http2_server)
		assert after["n_streams"] == before["n_streams"] + 1

		assert ws.http_web_socket_client_close (client, ws.HTTP_WEB_SOCKET_CLOSE_CODE_NORMAL, None) == 0
		ws.http_web_socket_client_wait (client)
		ws.http_web_socket_client_delete (client)
