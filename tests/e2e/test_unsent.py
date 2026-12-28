"""The responses that cerver does not send completely since its 2.0.8: the ones without a body & the ones that nobody reads."""

import pytest
import socket
import threading
import time

from cerver.http import HTTP_STATUS_NO_CONTENT
from cerver.http import HTTP_STATUS_NOT_MODIFIED
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_response_json_send
from cerver.http import http_response_send_file
from cerver.http import http_response_stream_send
from cerver.lib import lib_version_key
from cerver.testing import HttpTestClient
from cerver.version import cerver_version_get

pytestmark = [
	pytest.mark.e2e,
	pytest.mark.skipif (
		lib_version_key (cerver_version_get ().decode ("utf-8")) < lib_version_key ("2.0.8"), reason="it needs cerver 2.0.8"
	)
]

WAIT_SECONDS = 8

# the drain of the client of the tests, the grace of cerver & what a machine with load can add
STOP_SECONDS = 12

STATUSES = {"no-content": HTTP_STATUS_NO_CONTENT, "not-modified": HTTP_STATUS_NOT_MODIFIED}

PIECE = b"0" * (1 << 16)
RECEIVE_SIZE = 1 << 12

started = threading.Event ()
ended = threading.Event ()

def pieces_forever ():
	while (True):
		yield PIECE
		started.set ()

def create_service (port: int) -> int:
	service = http_cerver_configuration ("unsent", port=port, n_threads=2)
	api = http_group (http_cerver_get (service), "api")

	def routes (name: str, status: int):
		@api.get (f"/json/{name}")
		def json (http_receive, request):
			http_response_json_send (http_receive, status, {"not": "sent"})

		@api.get (f"/file/{name}")
		def file (http_receive, request):
			http_response_send_file (http_receive, status, __file__.encode ("utf-8"))

		@api.get (f"/stream/{name}")
		def stream (http_receive, request):
			http_response_stream_send (http_receive, [b"not sent"], status=status)

	for name, status in STATUSES.items ():
		routes (name, status)

	@api.get ("/forever")
	def forever (http_receive, request):
		try:
			http_response_stream_send (http_receive, pieces_forever ())

		finally:
			ended.set ()

	return service

def request_send (client: HttpTestClient, path: str) -> socket.socket:
	"""Sends a request with a small window to receive, and returns its connection."""
	connection = socket.socket (socket.AF_INET, socket.SOCK_STREAM)
	connection.setsockopt (socket.SOL_SOCKET, socket.SO_RCVBUF, RECEIVE_SIZE)
	connection.settimeout (WAIT_SECONDS)
	connection.connect (("127.0.0.1", client.port))
	connection.sendall (f"GET {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode ("utf-8"))

	return connection

class TestWithoutBody:

	@pytest.fixture (scope="class")
	def client (self):
		with HttpTestClient (create_service, timeout=WAIT_SECONDS) as test_client:
			yield test_client

	@pytest.mark.parametrize ("name", STATUSES)
	@pytest.mark.parametrize ("kind", ["json", "file", "stream"])
	def test_the_body_of_the_handler_is_not_sent (self, client, kind, name):
		# http.client never reads the body of these statuses, the socket has every byte
		received = b""
		with request_send (client, f"/api/{kind}/{name}") as connection:
			while (piece := connection.recv (RECEIVE_SIZE)):
				received += piece

		header, end, body = received.partition (b"\r\n\r\n")

		assert header.startswith (f"HTTP/1.1 {int (STATUSES[name])} ".encode ("utf-8"))
		assert end == b"\r\n\r\n"
		assert body == b""

		if (STATUSES[name] == HTTP_STATUS_NO_CONTENT):
			assert b"content-length" not in header.lower ()
			assert b"transfer-encoding" not in header.lower ()

class TestStop:

	@pytest.mark.slow
	def test_a_client_that_does_not_read_does_not_keep_the_handler (self):
		started.clear ()
		ended.clear ()

		with HttpTestClient (create_service, timeout=WAIT_SECONDS) as client:
			connection = request_send (client, "/api/forever")
			assert started.wait (WAIT_SECONDS)

			begin = time.monotonic ()

		with connection:
			assert ended.wait (1)
			assert (time.monotonic () - begin) < STOP_SECONDS
