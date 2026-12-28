"""The routes that ask for the certificate of the client, end to end: the server of e2e/mtls.py over TLS.

A client without a certificate gets one response, the 403, and the handler never runs. The status alone does not prove
it: each test reads its connection until it closes and compares how many times the handlers ran.
"""

import json
import socket
import ssl
import time
import pytest
from pathlib import Path

import h2.config
import h2.connection

from e2e.conftest import SERVER_ADDRESS, REQUEST_SECONDS, RESPONSE_SIZE
from e2e.conftest import certificate_create, output, start, stop, wait_listening
from e2e.test_http2_server import Http2Client

pytestmark = [pytest.mark.e2e]

MTLS_SCRIPT = Path (__file__).parent / "mtls.py"

MTLS_PORT = 8079

HTTP1_ALPN = "http/1.1"
HTTP2_ALPN = "h2"

STATUS_LINE = b"HTTP/1.1 "
STATUS_OK = b"200"
STATUS_FORBIDDEN = b"403"

RUNS_PATH = "/api/runs"
OPEN_PATH = "/api/open"

BODY = b"a body that nobody asked for"

# a handler that runs after its 403 has this time to be counted
SETTLE_SECONDS = 0.25

# the method, the path, the body & the name of the handler
ROUTES = [
	pytest.param ("GET", "/api/route", None, "route get", id="route"),
	pytest.param ("POST", "/api/route", BODY, "route post", id="route-body"),
	pytest.param ("POST", "/api/route", b"", "route post", id="route-empty-body"),
	pytest.param ("POST", "/api/route/stream", BODY, "route stream", id="route-stream"),
	pytest.param ("GET", "/api/group/item", None, "group get", id="group"),
	pytest.param ("POST", "/api/group/item", BODY, "group post", id="group-body"),
	pytest.param ("POST", "/api/group/below/item", BODY, "below post", id="group-below")
]

def _connect (alpn: str, certificate: tuple | None = None) -> ssl.SSLSocket:
	"""Connects with TLS, with the certificate of a client or without one."""
	context = ssl.create_default_context ()
	context.check_hostname = False
	context.verify_mode = ssl.CERT_NONE
	context.set_alpn_protocols ([alpn])
	if (certificate):
		context.load_cert_chain (*certificate)

	connection = context.wrap_socket (socket.create_connection ((SERVER_ADDRESS, MTLS_PORT), timeout=REQUEST_SECONDS))
	assert connection.selected_alpn_protocol () == alpn

	return connection

def _http1 (method: str, path: str, body: bytes | None = None, certificate: tuple | None = None) -> bytes:
	"""Sends a request that closes its connection, returns every byte until the close."""
	head = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n"
	if (body is not None):
		head += f"Content-Length: {len (body)}\r\n"

	pieces = []

	with _connect (HTTP1_ALPN, certificate) as connection:
		connection.sendall (head.encode ("ascii") + b"\r\n" + (body or b""))

		try:
			while (piece := connection.recv (RESPONSE_SIZE)):
				pieces.append (piece)

		# a cerver that closes with a part of the body unread
		except (ConnectionResetError, ssl.SSLEOFError):
			pass

	return b"".join (pieces)

def _statuses (received: bytes) -> list:
	"""Returns the status of each response that is in the bytes of a connection."""
	return [part[:3] for part in received.split (STATUS_LINE)[1:]]

class MtlsHttp2Client (Http2Client):
	"""The client of HTTP/2 of the tier over TLS."""

	def __init__ (self, certificate: tuple | None = None):
		self.socket = _connect (HTTP2_ALPN, certificate)
		self.connection = h2.connection.H2Connection (
			config=h2.config.H2Configuration (client_side=True, header_encoding=None)
		)
		self.responses = {}
		self.settings = {}
		self.acknowledges = True

		self.connection.initiate_connection ()
		self._flush ()

def _http2 (method: str, path: str, body: bytes | None = None, certificate: tuple | None = None):
	client = MtlsHttp2Client (certificate)
	stream_id = client.request (method, path, body)
	response = client.wait ()[stream_id]
	client.close ()

	return response

def _runs () -> dict:
	time.sleep (SETTLE_SECONDS)

	return json.loads (_http1 ("GET", RUNS_PATH).partition (b"\r\n\r\n")[2])

@pytest.fixture (scope="module")
def client_certificate (tmp_path_factory) -> tuple:
	return certificate_create (tmp_path_factory.mktemp ("client"))

@pytest.fixture (scope="module")
def mtls_server (certificate, client_certificate):
	process = start ([
		"python3", "-u", str (MTLS_SCRIPT), str (MTLS_PORT), *(str (path) for path in certificate), str (client_certificate[0])
	])

	if (not wait_listening (process, MTLS_PORT)):
		stop (process)
		pytest.fail (f"the server did not listen:\n{output (process)}")

	yield process

	code = stop (process)

	assert code == 0, f"the server exited {code}:\n{output (process)}"

class TestWithoutCertificate:

	@pytest.mark.parametrize ("method, path, body, name", ROUTES)
	def test_http1_answers_once_and_never_runs (self, mtls_server, method, path, body, name):
		before = _runs ()

		received = _http1 (method, path, body)

		assert _runs () == before, received
		assert _statuses (received) == [STATUS_FORBIDDEN], received

	@pytest.mark.parametrize ("method, path, body, name", ROUTES)
	def test_http2_answers_once_and_never_runs (self, mtls_server, method, path, body, name):
		before = _runs ()

		response = _http2 (method, path, body)

		assert _runs () == before, response.body
		assert response.status == STATUS_FORBIDDEN

	def test_a_route_that_asks_for_nothing (self, mtls_server):
		assert _statuses (_http1 ("GET", OPEN_PATH)) == [STATUS_OK]
		assert _http2 ("GET", OPEN_PATH).status == STATUS_OK

class TestWithCertificate:

	@pytest.mark.parametrize ("method, path, body, name", ROUTES)
	def test_http1_runs_once (self, mtls_server, client_certificate, method, path, body, name):
		before = _runs ().get (name, 0)

		received = _http1 (method, path, body, client_certificate)

		assert _statuses (received) == [STATUS_OK], received
		assert json.loads (received.partition (b"\r\n\r\n")[2])["certificate"]
		assert _runs ()[name] == before + 1

	@pytest.mark.parametrize ("method, path, body, name", ROUTES)
	def test_http2_runs_once (self, mtls_server, client_certificate, method, path, body, name):
		before = _runs ().get (name, 0)

		response = _http2 (method, path, body, client_certificate)

		assert response.status == STATUS_OK
		assert json.loads (response.body)["certificate"]
		assert _runs ()[name] == before + 1
