"""The listeners of a cerver end to end (cerver 2.1b-30): the server of e2e/listeners.py, with four ports.

The routes of a group with a listener are a 404 in the other ones, only one listener has TLS, and another one
redirects to it.
"""

import http.client
import json
import pytest
import ssl
from pathlib import Path

from e2e.conftest import REQUEST_SECONDS
from e2e.conftest import SERVER_ADDRESS
from e2e.conftest import certificate_create
from e2e.conftest import output
from e2e.conftest import start
from e2e.conftest import stop
from e2e.conftest import wait_listening

pytestmark = [pytest.mark.e2e]

LISTENERS_SCRIPT = Path (__file__).parent / "listeners.py"

MAIN_PORT = 8074
ADMIN_PORT = 8075
SECURE_PORT = 8076
REDIRECT_PORT = 8077

PORTS = [MAIN_PORT, ADMIN_PORT, SECURE_PORT, REDIRECT_PORT]

PORT_PATH = "/api/public/port"
ADMIN_PATH = "/api/admin/listeners"
RELOAD_PATH = "/api/admin/reload"
INHERITED_PATH = "/api/admin/inherited/hello"

HSTS_HEADER = "Strict-Transport-Security"
HSTS_VALUE = "max-age=300"

STATUS_OK = 200
STATUS_PERMANENT_REDIRECT = 308
STATUS_NOT_FOUND = 404

@pytest.fixture (scope="module")
def certificate (tmp_path_factory) -> tuple:
	"""The one of this server, that the test of the reload replaces."""
	return certificate_create (tmp_path_factory.mktemp ("listeners"))

@pytest.fixture (scope="module")
def listeners_server (certificate):
	process = start ([
		"python3", "-u", str (LISTENERS_SCRIPT), *(str (port) for port in PORTS), *(str (path) for path in certificate)
	])

	if (not all (wait_listening (process, port) for port in PORTS)):
		stop (process)
		pytest.fail (f"the server did not listen:\n{output (process)}")

	yield process

	code = stop (process)

	assert code == 0, f"the server exited {code}:\n{output (process)}"

def _request (port: int, path: str, chain: Path | None = None, method: str = "GET"):
	"""Asks a port, over TLS when there is a chain to verify it with; returns the response and its body."""
	if (chain):
		context = ssl.create_default_context (cafile=str (chain))
		connection = http.client.HTTPSConnection (SERVER_ADDRESS, port, timeout=REQUEST_SECONDS, context=context)

	else:
		connection = http.client.HTTPConnection (SERVER_ADDRESS, port, timeout=REQUEST_SECONDS)

	try:
		connection.request (method, path)
		response = connection.getresponse ()
		return response, response.read ()

	finally:
		connection.close ()

class TestListeners:

	@pytest.mark.parametrize ("port", [MAIN_PORT, ADMIN_PORT])
	def test_a_group_without_a_listener_is_in_all_of_them (self, listeners_server, port):
		response, body = _request (port, PORT_PATH)

		assert response.status == STATUS_OK, output (listeners_server)
		assert json.loads (body) == {"port": port}

	@pytest.mark.parametrize ("path", [ADMIN_PATH, INHERITED_PATH])
	def test_a_group_with_a_listener_is_only_in_it (self, listeners_server, certificate, path):
		assert _request (ADMIN_PORT, path)[0].status == STATUS_OK, output (listeners_server)
		assert _request (MAIN_PORT, path)[0].status == STATUS_NOT_FOUND
		assert _request (SECURE_PORT, path, certificate[0])[0].status == STATUS_NOT_FOUND

	def test_the_ports_and_what_they_accepted (self, listeners_server):
		before = json.loads (_request (ADMIN_PORT, ADMIN_PATH)[1])["listeners"]
		_request (MAIN_PORT, PORT_PATH)
		after = json.loads (_request (ADMIN_PORT, ADMIN_PATH)[1])["listeners"]

		assert [listener["port"] for listener in after] == PORTS
		assert after[0]["accepted"] == before[0]["accepted"] + 1
		assert after[1]["accepted"] == before[1]["accepted"] + 1

class TestTlsOfAListener:

	def test_only_its_listener_has_tls (self, listeners_server, certificate):
		response, body = _request (SECURE_PORT, PORT_PATH, certificate[0])

		assert response.status == STATUS_OK, output (listeners_server)
		assert json.loads (body) == {"port": SECURE_PORT}

		with pytest.raises (ssl.SSLError):
			_request (MAIN_PORT, PORT_PATH, certificate[0])

	def test_the_reload_of_the_cerver_has_its_certificate (self, listeners_server, certificate):
		previous = certificate[0].read_text ()
		certificate_create (certificate[0].parent)
		assert certificate[0].read_text () != previous

		with pytest.raises (ssl.SSLError):
			_request (SECURE_PORT, PORT_PATH, certificate[0])

		response, body = _request (ADMIN_PORT, RELOAD_PATH, method="POST")
		assert response.status == STATUS_OK, output (listeners_server)
		assert json.loads (body) == {"failed": 0}

		assert _request (SECURE_PORT, PORT_PATH, certificate[0])[0].status == STATUS_OK, output (listeners_server)

	def test_hsts_is_only_sent_over_tls (self, listeners_server, certificate):
		assert _request (SECURE_PORT, PORT_PATH, certificate[0])[0].getheader (HSTS_HEADER) == HSTS_VALUE
		assert _request (MAIN_PORT, PORT_PATH)[0].getheader (HSTS_HEADER) is None

	def test_the_redirect_keeps_the_path_and_the_query (self, listeners_server):
		response, _ = _request (REDIRECT_PORT, f"{PORT_PATH}?a=1")

		assert response.status == STATUS_PERMANENT_REDIRECT, output (listeners_server)
		assert response.getheader ("Location") == f"https://localhost:{SECURE_PORT}{PORT_PATH}?a=1"
