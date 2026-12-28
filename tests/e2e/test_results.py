"""The handlers that return their data: each request is answered once, in every way that a handler can end."""

import contextlib
import http.client
import json
import pytest
import socket
import struct
import sys
import threading
from datetime import datetime

from cerver import cerver_set_handler_type
from cerver.http import HTTP_CONTENT_TYPE_TXT
from cerver.http import HTTP_HEADER_ACCESS_CONTROL_ALLOW_ORIGIN
from cerver.http import HTTP_JSON_RESPONDED
from cerver.http import HTTP_STATUS_ACCEPTED
from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HTTP_STATUS_NOT_FOUND
from cerver.http import HTTP_STATUS_NO_CONTENT
from cerver.http import HTTP_STATUS_OK
from cerver.http import HTTP_STATUS_RESET_CONTENT
from cerver.http import HttpError
from cerver.http import HttpJson
from cerver.http import HttpResult
from cerver.http import http_cerver_add_responses_header
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_keep_alive
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_receive_is_client_gone
from cerver.http import http_response_csv_send
from cerver.http import http_response_json_send
from cerver.http import http_response_send_file
from cerver.http import http_response_stream_send
from cerver.testing import HttpTestClient

from handler import handler_type
from handler import keep_alive_configure

pytestmark = [pytest.mark.e2e]

SERVER_ERROR = {"error": "Internal error!"}

SECRET = "the secret of the exception"

GONE_BODY_SIZE = 1 << 24

# more than what is joined before the headers are sent
STREAM_SIZE = 1 << 16
WAIT_SECONDS = 4

FILE_PATH = b"/home/pycerver/LICENSE"

# SO_LINGER with no time: the close sends a RST
LINGER_RESET = struct.pack ("ii", 1, 0)

errors = []
afters = []
after_ran = threading.Event ()
left = threading.Event ()

def after_record (request, result, error, seconds):
	afters.append ((result, error, seconds))
	after_ran.set ()

def fail (*arguments):
	raise RuntimeError ("the function of the application")

recorded = HttpJson (on_error=lambda request, error: errors.append (error), after=after_record)
broken = HttpJson (on_error=fail, after=fail)
custom = HttpJson (encode=lambda data: json.dumps (data, default=str))

def item_find ():
	raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"}, {"Location": "/api"})

def raises (error):
	def handler (http_receive, request):
		raise error

	return handler

def with_headers (headers):
	return lambda http_receive, request: HttpResult ({}, headers=headers)

def stream (http_receive, request):
	http_response_stream_send (http_receive, iter ([b"one", b"two"]), content_type=HTTP_CONTENT_TYPE_TXT)

def stream_then_error (http_receive, request):
	stream (http_receive, request)
	raise RuntimeError (SECRET)

def stream_cut (http_receive, request):
	def pieces ():
		yield b"x" * STREAM_SIZE
		raise RuntimeError (SECRET)

	http_response_stream_send (http_receive, pieces ())

def stream_then_http_error (http_receive, request):
	http_response_stream_send (http_receive, [b"one", b"two"])
	raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": SECRET})

def file (http_receive, request):
	http_response_send_file (http_receive, HTTP_STATUS_OK, FILE_PATH)

def sent_then_marked (http_receive, request):
	http_response_json_send (http_receive, HTTP_STATUS_ACCEPTED, {"sent": "by the handler"})
	return HTTP_JSON_RESPONDED

def sent_then_data (http_receive, request):
	http_response_json_send (http_receive, HTTP_STATUS_ACCEPTED, {"sent": "by the handler"})
	return {"second": "response"}

def gone (http_receive, request):
	left.wait (WAIT_SECONDS)

	while (not http_receive_is_client_gone (http_receive)):
		pass

	return "x" * GONE_BODY_SIZE

HANDLERS = {
	"dict": lambda http_receive, request: {"name": "ñandú"},
	"list": lambda http_receive, request: [1, 2],
	"none": lambda http_receive, request: None,
	"created": lambda http_receive, request: HttpResult ({"id": 1}, HTTP_STATUS_CREATED, {"Location": "/api/1"}),
	"empty": lambda http_receive, request: HttpResult ({"not": "sent"}, HTTP_STATUS_NO_CONTENT),
	"reset": lambda http_receive, request: HttpResult (status=HTTP_STATUS_RESET_CONTENT),
	"http-error": lambda http_receive, request: item_find (),
	"exception": raises (RuntimeError (SECRET)),
	"exit": lambda http_receive, request: sys.exit (SECRET),
	"date": lambda http_receive, request: datetime (2026, 12, 25),
	"nan": lambda http_receive, request: float ("nan"),
	"status": lambda http_receive, request: HttpResult ({}, 99),
	"named": with_headers ({"X-Trace": "one"}),
	"cookies": with_headers ({"Set-Cookie": ["a=1", b"b=2"], "Age": 4}),
	"type": with_headers ({"content-type": "application/problem+json"}),
	"unknown": with_headers ({"X Other": "value"}),
	"break": with_headers ({"Location": "/\r\nSet-Cookie: stolen=1"}),
	"nul": with_headers ({"Location": "/a\0b"}),
	"length": with_headers ({"Content-Length": "1"}),
	"object": with_headers ({"Location": 1.5}),
	"long": with_headers ({"Location": "h" * (1 << 20)}),
	"stream": stream,
	"stream-error": stream_then_error,
	"stream-cut": stream_cut,
	"stream-http-error": stream_then_http_error,
	"file": file,
	"marked": sent_then_marked,
	"twice": sent_then_data,
	"gone": gone
}

def create_service (port: int) -> int:
	service = http_cerver_configuration ("results", port=port, n_threads=4)
	cerver_set_handler_type (service, handler_type ())
	keep_alive_configure (http_cerver_get (service))
	http_cerver = http_cerver_get (service)

	for prefix, decorator in (("json", http_json), ("recorded", recorded), ("broken", broken), ("custom", custom)):
		group = http_group (http_cerver, prefix)
		for name, handler in HANDLERS.items ():
			group.get (f"/{name}") (decorator (handler))

	@http_group (http_cerver, "plain").get ("/")
	def plain (http_receive, request):
		http_response_json_send (http_receive, HTTP_STATUS_CREATED, {"plain": True})

	return service

@pytest.fixture (scope="module")
def client ():
	with HttpTestClient (create_service) as test_client:
		yield test_client

@pytest.fixture (autouse=True)
def records ():
	errors.clear ()
	afters.clear ()
	after_ran.clear ()
	left.clear ()

def raw (client, path: str) -> bytes:
	"""Reads every byte of the connection, so a second response would be seen."""
	with socket.create_connection (("127.0.0.1", client.port), timeout=WAIT_SECONDS) as connection:
		connection.sendall (f"GET {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode ("utf-8"))

		response = b""
		while (piece := connection.recv (1 << 16)):
			response += piece

	return response

def recorded_after () -> tuple:
	assert after_ran.wait (WAIT_SECONDS)
	assert len (afters) == 1

	return afters[0]

class TestData:

	@pytest.mark.parametrize ("name, status, body", [
		("dict", 200, {"name": "ñandú"}), ("list", 200, [1, 2]), ("none", 200, None), ("created", 201, {"id": 1}),
		("http-error", 404, {"error": "Not found!"})
	])
	def test_what_a_handler_returns (self, client, name, status, body):
		response = client.get (f"/json/{name}")

		assert response.status == status
		assert response.json () == body
		assert response.headers["Content-Type"].startswith ("application/json")
		assert int (response.headers["Content-Length"]) == len (response.body)

	def test_the_headers_of_a_result (self, client):
		assert client.get ("/json/created").headers["Location"] == "/api/1"
		assert client.get ("/json/http-error").headers["Location"] == "/api"

		headers = client.get ("/json/cookies").headers
		assert headers.get_all ("Set-Cookie") == ["a=1", "b=2"]
		assert headers["Age"] == "4"

	def test_a_header_without_a_constant (self, client):
		assert client.get ("/json/named").headers["X-Trace"] == "one"

	def test_the_content_type_is_replaced (self, client):
		assert client.get ("/json/type").headers.get_all ("Content-Type") == ["application/problem+json"]

	def test_a_status_without_a_body (self, client):
		response = client.get ("/json/empty")

		assert response.status == 204
		assert response.body == b""
		assert "Content-Length" not in response.headers
		assert "Content-Type" not in response.headers

		assert client.get ("/json/reset").headers["Content-Length"] == "0"

	def test_head (self, client):
		response = client.head ("/json/dict")

		assert response.status == 200
		assert response.body == b""

	def test_another_encoder (self, client):
		assert client.get ("/custom/date").json () == "2026-12-25 00:00:00"

	def test_a_handler_without_the_decorator (self, client):
		response = client.get ("/plain")

		assert response.status == 201
		assert response.json () == {"plain": True}

class TestErrors:

	@pytest.mark.parametrize ("prefix", ["json", "recorded", "broken"])
	@pytest.mark.parametrize ("name", [
		"exception", "exit", "date", "nan", "status", "unknown", "break", "nul", "length", "object", "long"
	])
	def test_a_500_with_a_fixed_body (self, client, prefix, name):
		response = raw (client, f"/{prefix}/{name}")

		assert response.count (b"HTTP/1.1 ") == 1
		assert response.startswith (b"HTTP/1.1 500")
		assert json.loads (response.split (b"\r\n\r\n", 1)[1]) == SERVER_ERROR
		assert SECRET.encode ("utf-8") not in response
		assert b"stolen" not in response

	def test_the_functions_get_the_error (self, client):
		client.get ("/recorded/exception")
		result, error, seconds = recorded_after ()

		assert errors == [error]
		assert str (error) == SECRET
		assert (result.status, result.data) == (500, SERVER_ERROR)
		assert seconds >= 0

	def test_an_http_error_is_not_an_exception (self, client):
		client.get ("/recorded/http-error")
		result, error, _ = recorded_after ()

		assert result.status == 404
		assert error is None
		assert errors == []

	def test_the_decorators_in_the_wrong_order (self):
		service = http_cerver_configuration ("order", port=0)
		handler = http_group (http_cerver_get (service), "api").get ("/") (lambda http_receive, request: None)

		with pytest.raises (TypeError):
			http_json (handler)

class TestResponded:

	@pytest.mark.parametrize ("name, status, body", [
		("stream", b"200", b"6\r\nonetwo\r\n0\r\n\r\n"), ("stream-error", b"200", b"6\r\nonetwo\r\n0\r\n\r\n"), ("file", b"200", b"MIT License"),
		("marked", b"202", b"by the handler"), ("twice", b"202", b"by the handler")
	])
	def test_the_response_of_the_handler_is_the_only_one (self, client, name, status, body):
		response = raw (client, f"/recorded/{name}")

		assert response.startswith (b"HTTP/1.1 " + status)
		assert body in response
		assert response.count (b"HTTP/1.1 ") == 1
		assert b"Internal error!" not in response
		assert b"\"second\"" not in response

		assert recorded_after ()[0] is None

	def test_a_stream_that_fails_does_not_end (self, client):
		response = raw (client, "/recorded/stream-cut")

		assert response.startswith (b"HTTP/1.1 200")
		assert response.count (b"HTTP/1.1 ") == 1
		assert b"x" * STREAM_SIZE in response
		assert not response.endswith (b"0\r\n\r\n")

		result, error, _ = recorded_after ()
		assert result is None
		assert errors == [error]

	def test_an_http_error_after_the_response_is_an_exception (self, client):
		response = raw (client, "/recorded/stream-http-error")
		result, error, _ = recorded_after ()

		assert response.startswith (b"HTTP/1.1 200")
		assert SECRET.encode ("utf-8") not in response
		assert result is None
		assert isinstance (error, HttpError)
		assert errors == [error]

	def test_a_client_that_left (self, client):
		with socket.create_connection (("127.0.0.1", client.port), timeout=WAIT_SECONDS) as connection:
			connection.sendall (b"GET /recorded/gone HTTP/1.1\r\nHost: localhost\r\n\r\n")
			connection.setsockopt (socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)

		left.set ()

		result, error, _ = recorded_after ()
		assert result.status == 200
		assert error is None

		assert client.get ("/json/dict").status == 200

class TestCervers:

	def test_the_default_headers_are_the_ones_of_its_cerver (self):
		def creates (name: bytes):
			def create (port: int) -> int:
				service = create_service (port)
				http_cerver_add_responses_header (http_cerver_get (service), HTTP_HEADER_ACCESS_CONTROL_ALLOW_ORIGIN, name)

				return service

			return create

		with HttpTestClient (creates (b"first")) as first, HttpTestClient (creates (b"second")) as second:
			for test_client, name in ((first, "first"), (second, "second"), (first, "first")):
				for path in ("/json/dict", "/json/exception"):
					assert test_client.get (path).headers.get_all ("Access-Control-Allow-Origin") == [name]

	def test_a_connection_that_is_kept (self):
		def create (port: int) -> int:
			service = create_service (port)
			http_cerver_set_keep_alive (http_cerver_get (service), True)

			@http_group (http_cerver_get (service), "kept").get ("/csv")
			def rows (http_receive, request):
				http_response_csv_send (http_receive, [["one", 1], ["two", 2]], "rows.csv")

			return service

		with HttpTestClient (create) as test_client:
			with contextlib.closing (http.client.HTTPConnection ("127.0.0.1", test_client.port, timeout=8)) as connection:
				connection.connect ()
				kept = connection.sock

				bodies = []
				for path in ("/json/dict", "/kept/csv", "/json/exception", "/json/dict"):
					connection.request ("GET", path)
					bodies.append (connection.getresponse ().read ())

					assert connection.sock is kept

		assert bodies[0] == bodies[3]
		assert b"one,1\r\ntwo,2\r\n" in bodies[1]
		assert b"Internal error!" in bodies[2]
