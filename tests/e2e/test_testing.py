"""HttpTestClient: real cervers that run in a thread of the process of the tests, each one in a free port."""

import http.client
import pytest
import threading
import time

from cerver import cerver_create_web
from cerver import cerver_set_handler_type
from cerver.http import HTTP_ROUTE_MODIFIER_MULTI_PART
from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_not_found_handler
from cerver.http import http_group
from cerver.http import http_request_get_body_json
from cerver.http import http_request_get_method
from cerver.http import http_request_get_n_files
from cerver.http import http_request_get_n_values
from cerver.http import http_request_get_query_value_string
from cerver.http import http_request_method_to_string
from cerver.http import http_response_json_send
from cerver.testing import HttpTestClient

from handler import handler_type

pytestmark = [pytest.mark.e2e]

CLIENTS = 10
THREADS = 2

SHORT_TIMEOUT = 0.3
SLOW_SECONDS = 0.5

STUCK_NAME = b"testing-without-handler"
STUCK_CONNECTION_QUEUE = 4

FILE_CONTENT = b"\x00\x01 content \r\n--other"

released = threading.Event ()

def create_service (port: int) -> int:
	service = http_cerver_configuration ("testing", port=port, n_threads=THREADS)
	cerver_set_handler_type (service, handler_type ())

	http_cerver = http_cerver_get (service)
	http_cerver_set_not_found_handler (http_cerver)

	api = http_group (http_cerver, "api")

	def echo (http_receive, request):
		http_response_json_send (http_receive, HTTP_STATUS_OK, {
			"method": http_request_method_to_string (http_request_get_method (request)).decode ("utf-8"),
			"a": http_request_get_query_value_string (request, "a"),
			"body": http_request_get_body_json (request)
		})

	api.get ("/echo") (echo)
	api.post ("/echo") (echo)
	api.put ("/echo") (echo)
	api.patch ("/echo") (echo)
	api.delete ("/echo") (echo)

	@api.post ("/files", modifier=HTTP_ROUTE_MODIFIER_MULTI_PART)
	def files (http_receive, request):
		http_response_json_send (http_receive, HTTP_STATUS_CREATED, {
			"files": http_request_get_n_files (request), "values": http_request_get_n_values (request)
		})

	@api.get ("/slow")
	def slow (http_receive, request):
		time.sleep (SLOW_SECONDS)
		http_response_json_send (http_receive, HTTP_STATUS_OK, {})

	@api.get ("/stuck")
	def stuck (http_receive, request):
		released.wait ()
		http_response_json_send (http_receive, HTTP_STATUS_OK, {})

	return service

class TestRequests:

	def test_each_method (self):
		with HttpTestClient (create_service) as client:
			assert client.get ("/api/echo?a=1").json () == {"method": "GET", "a": "1", "body": None}
			assert client.delete ("/api/echo").json ()["method"] == "DELETE"

			for method in ("post", "put", "patch"):
				response = getattr (client, method) ("/api/echo", json={"key": "ñandú"})

				assert response.status == 200
				assert response.json () == {"method": method.upper (), "a": None, "body": {"key": "ñandú"}}

	def test_head_has_no_body (self):
		with HttpTestClient (create_service) as client:
			response = client.head ("/api/echo")

			assert response.status == 200
			assert response.body == b""
			assert int (response.headers["Content-Length"]) > 0

	def test_an_upload (self):
		with HttpTestClient (create_service) as client:
			response = client.upload (
				"/api/files", {"one": ("one.bin", FILE_CONTENT), "two": ("two.txt", b"text", "text/plain")}, {"name": "value"}
			)

			assert response.status == 201
			assert response.json () == {"files": 2, "values": 1}

	def test_a_json_body_with_another_content_type (self):
		with HttpTestClient (create_service) as client:
			response = client.post ("/api/echo", body='{"key": 1}', headers={"Content-Type": "text/plain"})

			assert response.status == 200
			assert response.json ()["body"] == {"key": 1}

	def test_an_upload_to_a_route_that_does_not_ask_for_it (self):
		with HttpTestClient (create_service) as client:
			response = client.upload ("/api/echo", {"file": ("a.txt", b"content")})

			assert response.status == 415

	def test_the_content_type_goes_once (self, monkeypatch):
		sent = []
		send = http.client.HTTPConnection.request

		def request_record (connection, method, path, body, headers):
			sent.append (headers)
			send (connection, method, path, body=body, headers=headers)

		monkeypatch.setattr (http.client.HTTPConnection, "request", request_record)

		with HttpTestClient (create_service) as client:
			client.post ("/api/echo", json=1, headers={"content-type": "application/problem+json"})
			client.upload ("/api/upload", {"file": ("a.txt", b"content")}, headers={"content-type": "text/plain"})

		assert sent[0] == {"content-type": "application/problem+json", "Connection": "close"}
		assert list (sent[1]) == ["Content-Type", "Connection"]
		assert sent[1]["Content-Type"].startswith ("multipart/form-data")

	def test_a_route_that_does_not_exist (self):
		with HttpTestClient (create_service) as client:
			assert client.get ("/api/missing").status == 404

class TestCervers:

	def test_many_clients_one_after_another (self):
		for _ in range (CLIENTS):
			with HttpTestClient (create_service) as client:
				assert client.port != 0
				assert client.get ("/api/echo").status == 200

			with pytest.raises (OSError):
				client.get ("/api/echo")

	def test_two_cervers_at_once (self):
		with HttpTestClient (create_service) as first, HttpTestClient (create_service) as second:
			assert first.port != second.port

			assert first.get ("/api/echo").status == 200
			assert second.get ("/api/echo").status == 200

	def test_a_client_in_another_thread (self):
		statuses = []

		def run ():
			with HttpTestClient (create_service) as client:
				statuses.append (client.get ("/api/echo").status)

		thread = threading.Thread (target=run)
		thread.start ()
		thread.join ()

		assert statuses == [200]

	def test_a_cerver_that_is_not_created (self):
		with pytest.raises (RuntimeError, match="not created"):
			with HttpTestClient (lambda port: None):
				pass

	def test_a_cerver_that_does_not_start (self):
		# it has no handler type
		with pytest.raises (RuntimeError, match="failed to start"):
			with HttpTestClient (lambda port: cerver_create_web (STUCK_NAME, port, STUCK_CONNECTION_QUEUE)):
				pass

	def test_the_error_of_the_test_is_not_replaced (self, monkeypatch):
		def stop_failed (client):
			raise RuntimeError ("did not stop")

		client = HttpTestClient (create_service)
		stop = client.stop

		with pytest.raises (AssertionError, match="the one of the test"):
			with client:
				monkeypatch.setattr (HttpTestClient, "stop", stop_failed)
				raise AssertionError ("the one of the test")

		stop ()

	def test_a_fixed_port (self):
		# the test would talk to the other cerver, that has the port
		with HttpTestClient (create_service) as client:
			with pytest.raises (RuntimeError, match="does not use the port"):
				with HttpTestClient (lambda port: create_service (client.port)):
					pass

			assert client.get ("/api/echo").status == 200

	def test_the_error_of_the_test_is_the_one_raised (self):
		with pytest.raises (KeyError):
			with HttpTestClient (create_service):
				raise KeyError ("the test")

class TestTimeouts:

	def test_a_slow_request_that_ended_later (self):
		with HttpTestClient (create_service, timeout=SHORT_TIMEOUT) as client:
			with pytest.raises (TimeoutError):
				client.get ("/api/slow")

	def test_a_handler_that_never_ends (self):
		released.clear ()

		try:
			with pytest.raises (RuntimeError, match="did not end"):
				with HttpTestClient (create_service, timeout=SHORT_TIMEOUT) as client:
					with pytest.raises (TimeoutError):
						client.get ("/api/stuck")

		finally:
			released.set ()
