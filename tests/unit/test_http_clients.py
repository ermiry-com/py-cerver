"""Unit tests for http/clients.py - the client of HTTP requests, without a server."""

import ctypes
import pytest

from cerver.http import clients
from cerver.http import REQUEST_METHOD_GET, REQUEST_METHOD_POST

pytestmark = [pytest.mark.unit]

URL = "http://localhost:8080/api/hello?name=a"

# a value out of the tables of the client
OUT_OF_TABLE = 512

@pytest.fixture
def client ():
	client = clients.http_request_client_create ()
	assert client

	yield client

	clients.http_request_client_delete (client)

class TestRequest:

	def test_with_its_headers_and_its_body (self):
		request = clients.request_client_request (REQUEST_METHOD_POST, URL, {"X-Name": "value"}, "body")
		assert request

		clients.http_request_client_request_delete (request)

	@pytest.mark.parametrize ("url", [
		"", "localhost", "ws://localhost/", "ftp://localhost/", "http://user@localhost/", "http://localhost/a b",
		"http://localhost/\0a"
	])
	def test_invalid_url (self, url):
		assert clients.request_client_request (REQUEST_METHOD_GET, url) is None

	@pytest.mark.parametrize ("name, value", [
		("Host", "other"), ("Content-Length", "1"), ("Connection", "close"),
		("bad name", "value"), ("", "value"), ("X-Name", "value\r\nX-Other: 1"),
		("X-Name", "value\0other"), ("X-Name\0", "value")
	])
	def test_header_that_can_not_be_added (self, name, value):
		assert clients.request_client_request (REQUEST_METHOD_GET, URL, {name: value}) is None

	@pytest.mark.parametrize ("headers, body, error", [
		({"X-Id": 5}, None, ctypes.ArgumentError), (None, bytearray (b"body"), ctypes.ArgumentError),
		({"X-Name": "\ud800"}, None, UnicodeEncodeError)
	])
	def test_value_of_another_type_deletes_the_request (self, monkeypatch, headers, body, error):
		deleted = []
		request_delete = clients.http_request_client_request_delete

		def _delete (request):
			deleted.append (request)
			request_delete (request)

		monkeypatch.setattr (clients, "http_request_client_request_delete", _delete)

		with pytest.raises (error):
			clients.request_client_request (REQUEST_METHOD_POST, URL, headers, body)

		assert len (deleted) == 1

	def test_body_with_a_nul (self):
		request = clients.request_client_request (REQUEST_METHOD_POST, URL, None, b"a\0b")
		assert request

		clients.http_request_client_request_delete (request)

	def test_body_that_is_removed (self):
		request = clients.http_request_client_request_create (REQUEST_METHOD_POST, URL.encode ())

		assert clients.http_request_client_request_set_body (request, b"body", len (b"body")) == 0
		assert clients.http_request_client_request_set_body (request, None, 0) == 0

		clients.http_request_client_request_delete (request)

class TestClient:

	def test_settings (self, client):
		clients.http_request_client_set_timeouts (client, 1000, 2000)
		clients.http_request_client_set_redirects (client, 4)
		clients.http_request_client_set_max_body_size (client, 1 << 10)
		clients.http_request_client_set_http2 (client, clients.HTTP_REQUEST_CLIENT_HTTP2_NEVER)
		clients.http_request_client_set_pool (client, 0, 0)

	def test_tls_without_settings (self, client):
		assert clients.http_request_client_set_tls (client, None) == 1

	def test_send_without_a_request (self, client):
		response, error = clients.request_client_send (client, None)

		assert response is None
		assert error == clients.HTTP_REQUEST_CLIENT_ERROR_URL

class TestNone:

	def test_response (self):
		assert clients.http_request_client_response_status (None) == 0
		assert clients.http_request_client_response_protocol (None) == clients.HTTP_REQUEST_CLIENT_PROTOCOL_HTTP1
		assert clients.http_request_client_response_header (None, b"name") is None
		assert clients.http_request_client_response_url (None) is None
		assert clients.request_client_body (None) == b""

	def test_delete (self):
		clients.http_request_client_response_delete (None)
		clients.http_request_client_request_delete (None)
		clients.http_request_client_delete (None)

class TestNames:

	def test_errors (self):
		assert clients.http_request_client_error_to_string (clients.HTTP_REQUEST_CLIENT_ERROR_TOO_LARGE) == b"TooLarge"
		assert clients.http_request_client_error_description (clients.HTTP_REQUEST_CLIENT_ERROR_NONE) == b"No error"
		assert clients.http_request_client_error_to_string (OUT_OF_TABLE) == b"Unknown"
		assert clients.http_request_client_error_description (OUT_OF_TABLE) == b"Unknown error"
