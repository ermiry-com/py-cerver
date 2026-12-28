"""The bodies that a handler reads by pieces and do not arrive whole, and the TLS of the connection of a request."""

import errno
import http.client
import pytest
import socket
import ssl
import threading

from cerver import CERVER_LISTENER_MAIN
from cerver import cerver_set_handler_type
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_request_timeout
from cerver.http import http_group
from cerver.http import http_group_set_body_streaming
from cerver.http import http_json
from cerver.http import http_request_body_is_streaming
from cerver.http import http_request_body_stream
from cerver.http import http_request_get_scheme
from cerver.testing import HttpTestClient
from cerver.tls import cerver_listener_disable_tls
from cerver.tls import cerver_set_tls
from cerver.tls import tls_settings_add_certificate
from cerver.tls import tls_settings_create

from e2e.conftest import certificate_create
from handler import handler_type
from handler import keep_alive_configure

pytestmark = [pytest.mark.e2e]

ADDRESS = "127.0.0.1"
WAIT_SECONDS = 8

REQUEST_TIMEOUT_SECONDS = 1

PIECE = b"a piece of the body"
RECEIVE_SIZE = 4096

MAX_BODY_SIZE = 1 << 12
HEAD = b"POST /api/streamed/upload HTTP/1.1\r\nHost: localhost\r\n"

failures = []
started = threading.Event ()
failed = threading.Event ()

def create_service (port: int) -> int:
	service = http_cerver_configuration ("bodies", port=port, n_threads=4)
	cerver_set_handler_type (service, handler_type ())

	http_cerver = http_cerver_get (service)
	keep_alive_configure (http_cerver)
	http_cerver_set_request_timeout (http_cerver, REQUEST_TIMEOUT_SECONDS)

	streamed = http_group (http_cerver, "api/streamed")
	http_group_set_body_streaming (streamed.group, True)

	def upload (http_receive, request):
		size = 0
		try:
			for piece in http_request_body_stream (request):
				size += len (piece)
				started.set ()

		except OSError as error:
			failures.append (error.errno)
			failed.set ()
			raise

		return {"streaming": http_request_body_is_streaming (request), "size": size}

	streamed.post ("upload") (http_json (upload))
	streamed.post ("limited", max_body_size=MAX_BODY_SIZE) (http_json (upload))
	http_group (http_cerver, "api/whole").post ("upload") (http_json (upload))

	@http_group (http_cerver, "api").get ("scheme")
	@http_json
	def scheme (http_receive, request):
		return http_request_get_scheme (request).decode ("utf-8")

	return service

@pytest.fixture (autouse=True)
def records ():
	failures.clear ()
	started.clear ()
	failed.clear ()

@pytest.fixture (scope="module")
def client ():
	with HttpTestClient (create_service) as test_client:
		yield test_client

@pytest.fixture (scope="module")
def certificate (tmp_path_factory) -> tuple:
	return certificate_create (tmp_path_factory.mktemp ("bodies"))

def connect (client) -> socket.socket:
	return socket.create_connection ((ADDRESS, client.port), timeout=WAIT_SECONDS)

def answered (connection) -> bytes:
	"""Reads the only response of a connection until cerver closes it."""
	data = b""
	piece = connection.recv (RECEIVE_SIZE)
	while (piece):
		data += piece
		piece = connection.recv (RECEIVE_SIZE)

	assert data.count (b"HTTP/1.1 ") == 1

	return data

class TestGroup:

	@pytest.mark.parametrize ("group, streaming", [("streamed", True), ("whole", False)])
	def test_only_the_endpoints_of_the_group_read_by_pieces (self, client, group, streaming):
		response = client.post (f"/api/{group}/upload", body=PIECE)

		assert response.json () == {"streaming": streaming, "size": len (PIECE)}

class TestErrors:

	def test_a_body_that_is_not_valid (self, client):
		with connect (client) as connection:
			connection.sendall (HEAD + b"Transfer-Encoding: chunked\r\n\r\n4\r\nbody\r\n")
			assert started.wait (WAIT_SECONDS)

			connection.sendall (b"not a size\r\n")
			assert failed.wait (WAIT_SECONDS)
			assert answered (connection).startswith (b"HTTP/1.1 400 ")

		assert failures == [errno.EBADMSG]

	def test_a_body_that_does_not_arrive_in_time (self, client):
		with connect (client) as connection:
			connection.sendall (HEAD + b"Content-Length: 1024\r\n\r\n" + PIECE)
			assert failed.wait (WAIT_SECONDS)
			assert answered (connection).startswith (b"HTTP/1.1 408 ")

		assert failures == [errno.ETIMEDOUT]

	def test_a_body_over_its_limit (self, client):
		piece = b"%x\r\n%s\r\n" % (MAX_BODY_SIZE, b"x" * MAX_BODY_SIZE)
		with connect (client) as connection:
			connection.sendall (HEAD.replace (b"upload", b"limited") + b"Transfer-Encoding: chunked\r\n\r\n" + piece)
			assert started.wait (WAIT_SECONDS)

			connection.sendall (piece)
			assert failed.wait (WAIT_SECONDS)
			assert answered (connection).startswith (b"HTTP/1.1 413 ")

		assert failures == [errno.EFBIG]

	def test_a_cerver_that_stops (self):
		def create (port: int) -> int:
			service = create_service (port)
			# the read waits without a limit, only the stop of the cerver ends it
			http_cerver_set_request_timeout (http_cerver_get (service), 0)

			return service

		connection = None
		with HttpTestClient (create) as test_client:
			connection = connect (test_client)
			connection.sendall (HEAD + b"Content-Length: 1024\r\n\r\n" + PIECE)
			assert started.wait (WAIT_SECONDS)

		# the teardown of the exit waits for the handlers, and then it ends what they read
		connection.close ()

		assert failed.is_set ()
		assert failures == [errno.ECANCELED]

class TestTls:

	@pytest.fixture
	def create_with_tls (self, certificate):
		def create (port: int) -> int:
			service = create_service (port)

			settings = tls_settings_create ()
			assert tls_settings_add_certificate (settings, *(str (path).encode ("utf-8") for path in certificate)) == 0
			assert cerver_set_tls (service, settings) == 0

			return service

		return create

	def test_the_scheme (self, client, certificate, create_with_tls):
		assert client.get ("/api/scheme").json () == "http"

		with HttpTestClient (create_with_tls) as test_client:
			context = ssl.create_default_context (cafile=str (certificate[0]))
			connection = http.client.HTTPSConnection (ADDRESS, test_client.port, timeout=WAIT_SECONDS, context=context)
			connection.request ("GET", "/api/scheme")

			assert connection.getresponse ().read () == b"\"https\""
			connection.close ()

	def test_a_listener_without_the_tls_of_its_cerver (self, create_with_tls):
		def create (port: int) -> int:
			service = create_with_tls (port)
			assert cerver_listener_disable_tls (service, CERVER_LISTENER_MAIN) == 0

			return service

		with HttpTestClient (create) as test_client:
			assert test_client.get ("/api/scheme").json () == "http"
