"""Calls to other services: the time of a call is of all of it, only what can be repeated is sent again, and a service
that is down is not called for a while.

The services are sockets that answer what each test says, to be as slow and as broken as a real one can be.
"""

import json
import pytest
import socket
import threading
import time

from cerver import cerver_set_handler_type
from cerver.http import SERVICE_BREAKER_ALLOWED
from cerver.http import SERVICE_BREAKER_DENIED
from cerver.http import SERVICE_BREAKER_PROBE
from cerver.http import ServiceBreaker
from cerver.http import ServiceClient
from cerver.http import ServiceError
from cerver.http import ServiceTimeout
from cerver.http import ServiceUnavailable
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_request_id
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import service_deadline
from cerver.testing import HttpTestClient

from handler import handler_type

pytestmark = [pytest.mark.e2e]

ADDRESS = "127.0.0.1"

# what a slow test can take over its timeout
SLACK = 0.6

def response (status: int = 200, body: bytes = b"{}", headers: dict | None = None, close: bool = False) -> bytes:
	fields = {"Content-Length": len (body), **(headers or {})}
	if (close):
		fields["Connection"] = "close"

	lines = [f"HTTP/1.1 {status} Status"] + [f"{name}: {value}" for name, value in fields.items ()]

	return ("\r\n".join (lines) + "\r\n\r\n").encode ("utf-8") + body

class Service:
	"""A service of sockets: answer (connection, request, number) sends what it wants for each request that arrives."""

	def __init__ (self, answer):
		self.answer = answer
		self.requests = []
		self.connections = 0

		self.listener = socket.create_server ((ADDRESS, 0))
		self.port = self.listener.getsockname ()[1]
		self.url = f"http://{ADDRESS}:{self.port}"
		self.lock = threading.Lock ()
		self.open = []

		threading.Thread (target=self.accept, daemon=True).start ()

	def accept (self) -> None:
		try:
			while (True):
				connection, _ = self.listener.accept ()
				with self.lock:
					self.connections += 1
					self.open.append (connection)

				threading.Thread (target=self.serve, args=(connection, ), daemon=True).start ()

		except OSError:
			pass

	def read (self, connection) -> bytes | None:
		"""Returns a whole request with its body, None when the client closed."""
		data = b""
		while (b"\r\n\r\n" not in data):
			piece = connection.recv (1 << 16)
			if (not piece):
				return None

			data += piece

		head, _, body = data.partition (b"\r\n\r\n")
		length = 0
		for line in head.split (b"\r\n")[1:]:
			name, _, value = line.partition (b":")
			if (name.lower () == b"content-length"):
				length = int (value)

		while (len (body) < length):
			body += connection.recv (1 << 16)

		return head + b"\r\n\r\n" + body

	def serve (self, connection) -> None:
		try:
			while ((request := self.read (connection)) is not None):
				with self.lock:
					self.requests.append (request)
					number = len (self.requests)

				self.answer (connection, request, number)

		except OSError:
			pass

		finally:
			connection.close ()

	def close (self) -> None:
		self.listener.close ()
		with self.lock:
			for connection in self.open:
				try:
					connection.shutdown (socket.SHUT_RDWR)

				except OSError:
					pass

@pytest.fixture
def service ():
	services = []

	def create (answer) -> Service:
		services.append (Service (answer))
		return services[-1]

	yield create

	for created in services:
		created.close ()

def statuses (*values, **options):
	"""Returns an answer with one status for each request, the last one for the rest."""
	def answer (connection, request, number):
		connection.sendall (response (values[min (number, len (values)) - 1], **options))

	return answer

def header (request: bytes, name: str) -> str | None:
	for line in request.split (b"\r\n\r\n")[0].split (b"\r\n")[1:]:
		key, _, value = line.decode ("utf-8").partition (":")
		if (key.lower () == name.lower ()):
			return value.strip ()

	return None

def drip (data: bytes, seconds: float):
	"""Returns an answer that sends one byte from time to time, forever after its last one."""
	def answer (connection, request, number):
		for index in range (len (data)):
			connection.sendall (data[index:index + 1])
			time.sleep (seconds)

		time.sleep (60)

	return answer

class TestResponses:
	def test_a_call (self, service):
		created = service (lambda connection, request, number: connection.sendall (
			response (201, b'{"id": 1}', {"X-Other": "value"})
		))

		client = ServiceClient (created.url + "/api/", timeout=2, headers={"X-Service": "tests"})
		result = client.post ("/items", json={"name": "one"}, params={"a": "1 2"}, headers={"X-Call": "1"}, token="Bearer t")

		assert (result.status, result.ok (), result.json (), result.text ()) == (201, True, {"id": 1}, '{"id": 1}')
		assert result.headers["x-other"] == "value"

		request = created.requests[0]
		assert request.startswith (b"POST /api/items?a=1+2 HTTP/1.1\r\n")
		assert request.endswith (b'\r\n\r\n{"name": "one"}')
		assert header (request, "Content-Type") == "application/json"
		assert header (request, "Authorization") == "Bearer t"
		assert (header (request, "X-Service"), header (request, "X-Call")) == ("tests", "1")

	def test_any_status_is_a_response (self, service):
		client = ServiceClient (service (statuses (404, 500, 302, headers={"Location": "/other"})).url, timeout=2)

		assert [client.get ("/").status for _ in range (3)] == [404, 500, 302]

	def test_a_redirection_is_not_followed (self, service):
		created = service (statuses (302, headers={"Location": "/other"}))

		assert ServiceClient (created.url, timeout=2).get ("/").status == 302
		assert len (created.requests) == 1

	def test_the_token_and_the_key_are_not_sent_by_themselves (self, service):
		created = service (statuses (200))
		ServiceClient (created.url, timeout=2).get ("/")

		assert header (created.requests[0], "Authorization") is None
		assert header (created.requests[0], "Idempotency-Key") is None
		assert header (created.requests[0], "X-Request-Id") is None

	def test_the_connections_are_used_again (self, service):
		created = service (statuses (200))
		client = ServiceClient (created.url, timeout=2)

		for _ in range (5):
			assert client.get ("/").status == 200

		assert created.connections == 1

		client.close ()
		assert client.get ("/").status == 200
		assert created.connections == 2

	def test_a_connection_that_the_service_closed_is_opened_again (self, service):
		def answer (connection, request, number):
			connection.sendall (response ())
			if (number == 1):
				connection.shutdown (socket.SHUT_RDWR)

		created = service (answer)
		client = ServiceClient (created.url, timeout=2)

		assert client.get ("/").status == 200
		time.sleep (0.1)
		assert client.get ("/").status == 200
		assert created.connections == 2

	@pytest.mark.parametrize ("head", [
		b"HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: 200000\r\n\r\n",
		b"HTTP/1.1 200 OK\r\n\r\n",
		b"HTTP/1.0 200 OK\r\n\r\n"
	])
	def test_a_response_that_closes_its_connection_with_its_body_after_its_headers (self, service, head):
		def answer (connection, request, number):
			connection.sendall (head)
			time.sleep (0.2)
			connection.sendall (b"x" * 200000)
			connection.shutdown (socket.SHUT_RDWR)

		created = service (answer)
		client = ServiceClient (created.url, timeout=5)

		assert client.get ("/").body == b"x" * 200000
		assert client.get ("/").body == b"x" * 200000
		assert created.connections == 2

	def test_a_body_that_is_cut_is_not_a_response (self, service):
		def answer (connection, request, number):
			if (number == 1):
				connection.sendall (b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n" + b"x" * 10)
				connection.shutdown (socket.SHUT_RDWR)

			else:
				connection.sendall (response ())

		created = service (answer)
		client = ServiceClient (created.url, timeout=5)

		with pytest.raises (ServiceError):
			client.post ("/", json={})

		assert client.get ("/").status == 200
		assert created.connections == 2

	@pytest.mark.parametrize ("data", [
		b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\n",
		b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n",
		b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhe",
		b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
	])
	def test_a_body_that_is_cut_before_its_end (self, service, data):
		def answer (connection, request, number):
			if (number == 1):
				connection.sendall (data)
				connection.shutdown (socket.SHUT_RDWR)

			else:
				connection.sendall (response ())

		created = service (answer)
		client = ServiceClient (created.url, timeout=5)

		with pytest.raises (ServiceError):
			client.post ("/", json={})

		assert client.get ("/").status == 200
		assert created.connections == 2

	@pytest.mark.parametrize ("size", [b"-1", b"-5"])
	def test_a_chunk_with_a_size_below_zero_is_not_a_response (self, service, size):
		def answer (connection, request, number):
			connection.sendall (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + size + b"\r\n" + b"x" * 300000)
			connection.shutdown (socket.SHUT_RDWR)

		created = service (answer)

		with pytest.raises (ServiceError) as raised:
			ServiceClient (created.url, timeout=5, max_response_size=1000).post ("/", json={})

		# nothing of the body was kept
		assert len (getattr (raised.value.__cause__, "partial", b"")) <= 1000

	def test_a_chunked_body (self, service):
		created = service (lambda connection, request, number: connection.sendall (
			b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n1\r\n!\r\n0\r\n\r\n"
		))
		client = ServiceClient (created.url, timeout=5)

		assert [client.get ("/").body for _ in range (2)] == [b"hello!", b"hello!"]
		assert created.connections == 1

	def test_what_arrives_after_a_response_is_not_the_next_one (self, service):
		def answer (connection, request, number):
			body = b"one" if (number == 1) else b"two"
			connection.sendall (response (200, body) + (response (200, b"old") if (number == 1) else b""))

		created = service (answer)
		client = ServiceClient (created.url, timeout=5)

		assert client.get ("/").body == b"one"
		time.sleep (0.1)
		assert client.get ("/").body == b"two"
		assert created.connections == 2

	def test_the_connection_of_an_early_response_is_not_of_the_next_call (self, service):
		def answer (connection, request, number):
			if (number == 1):
				connection.sendall (b"HTTP/1.1 103 Early Hints\r\nLink: </a>\r\n\r\n")
				time.sleep (0.1)
				connection.sendall (response (200, b"one"))

			else:
				connection.sendall (response (200, b"two"))

		created = service (answer)
		client = ServiceClient (created.url, timeout=5)

		client.get ("/")
		time.sleep (0.2)
		assert client.get ("/").body == b"two"

	def test_a_json_with_thousands_of_levels_is_not_one (self, service):
		created = service (lambda connection, request, number: connection.sendall (response (200, b"[" * 100000)))

		with pytest.raises (ValueError):
			ServiceClient (created.url, timeout=5).get ("/").json ()

	@pytest.mark.parametrize ("path", ["api", "//other/x", "http://other:9/x", "/a?b=1", "/a#b", "/a b", "/a\r\nX: 1", "/\u00f1", ""])
	def test_a_path_that_is_not_one_of_the_service (self, service, path):
		created = service (statuses (200))

		with pytest.raises (ValueError):
			ServiceClient (created.url, timeout=2).get (path)

		assert created.requests == []

	@pytest.mark.parametrize ("headers", [
		{"X-Other": "a\r\nX-More: 1"}, {"X-Other": "a\r\n b"}, {"X-Other": "\u20ac"}, {"X-Other": None}, {"X Other": "a"},
		{"X-Other": "a\0b"}
	])
	def test_a_header_that_can_not_be_sent (self, service, headers):
		created = service (statuses (200))

		with pytest.raises (ValueError):
			ServiceClient (created.url, timeout=2).get ("/", headers=headers)

		assert created.requests == []

	def test_a_response_that_is_too_big (self, service):
		created = service (lambda connection, request, number: connection.sendall (response (200, b"x" * 2000)))

		with pytest.raises (ServiceError):
			ServiceClient (created.url, timeout=2, max_response_size=1000).get ("/")

		assert ServiceClient (created.url, timeout=2, max_response_size=2000).get ("/").body == b"x" * 2000

	def test_what_is_not_the_address_of_a_service (self):
		for url in (
			"images:5004", "ftp://images", "http://", "http://user:pass@images", "http://images?a=1", "http://images//e",
			"http://images/a b"
		):
			with pytest.raises (ValueError):
				ServiceClient (url, timeout=1)

		for timeout in (0, -1, None):
			with pytest.raises (ValueError):
				ServiceClient ("http://images", timeout=timeout)

		with pytest.raises (TypeError):
			ServiceClient ("http://images")

class TestTime:
	def test_a_service_that_drips_its_headers_ends_with_the_time (self, service):
		client = ServiceClient (service (drip (response (200, b"x" * 100), 0.05)).url, timeout=0.5)

		start = time.monotonic ()
		with pytest.raises (ServiceTimeout):
			client.get ("/")

		assert 0.4 < (time.monotonic () - start) < (0.5 + SLACK)

	def test_a_service_that_drips_its_body_ends_with_the_time (self, service):
		def answer (connection, request, number):
			connection.sendall (response (200, b"x" * 1000)[:-1000])
			drip (b"x" * 1000, 0.05) (connection, request, number)

		client = ServiceClient (service (answer).url, timeout=0.5)

		start = time.monotonic ()
		with pytest.raises (ServiceTimeout):
			client.get ("/")

		assert 0.4 < (time.monotonic () - start) < (0.5 + SLACK)

	def test_a_service_that_does_not_answer (self, service):
		created = service (lambda connection, request, number: time.sleep (60))

		start = time.monotonic ()
		with pytest.raises (ServiceTimeout):
			ServiceClient (created.url, timeout=0.3, retries=5).get ("/")

		assert (time.monotonic () - start) < (0.3 + SLACK)
		assert len (created.requests) == 1

	def test_the_time_is_of_the_call_with_its_retries (self, service):
		created = service (statuses (503))
		client = ServiceClient (created.url, timeout=0.5, retries=1000, backoff=0.05, max_backoff=0.05, breaker=ServiceBreaker (0))

		start = time.monotonic ()
		assert client.get ("/").status == 503

		assert (time.monotonic () - start) < (0.5 + SLACK)
		assert 2 < len (created.requests) < 1000

	def test_a_retry_that_does_not_end_in_time_returns_the_response_that_there_was (self, service):
		def answer (connection, request, number):
			if (number == 1):
				connection.sendall (response (503))

			else:
				time.sleep (60)

		created = service (answer)

		start = time.monotonic ()
		assert ServiceClient (created.url, timeout=2, retries=5, backoff=0.01).get ("/").status == 503

		assert 1.9 < (time.monotonic () - start) < (2 + SLACK)
		assert len (created.requests) == 2

	def test_the_same_when_the_time_ends_in_the_wait_after_a_retry_that_failed (self, service, monkeypatch):
		# the retry has its own connection: one that waited open is tried once more with a new one
		def answer (connection, request, number):
			if (number == 1):
				connection.sendall (response (503, close=True))

			else:
				connection.shutdown (socket.SHUT_RDWR)

		created = service (answer)
		client = ServiceClient (created.url, timeout=2, retries=5)

		# the wait that fits in the time, and ends after it
		def wait (attempt, response, deadline) -> bool:
			if (attempt > 0):
				time.sleep (max (0, deadline - time.monotonic ()) + 0.01)

			return True

		monkeypatch.setattr (client, "wait", wait)

		assert client.get ("/").status == 503
		assert len (created.requests) == 2

	def test_the_time_of_one_call (self, service):
		created = service (lambda connection, request, number: time.sleep (60))

		start = time.monotonic ()
		with pytest.raises (ServiceTimeout):
			ServiceClient (created.url, timeout=30).get ("/", timeout=0.2)

		assert (time.monotonic () - start) < (0.2 + SLACK)

	def test_a_deadline_that_several_calls_share (self, service):
		def answer (connection, request, number):
			time.sleep (0.2)
			connection.sendall (response ())

		client = ServiceClient (service (answer).url, timeout=30)
		deadline = service_deadline (0.5)

		start = time.monotonic ()
		assert client.get ("/", deadline=deadline).status == 200
		assert client.get ("/", deadline=deadline).status == 200
		with pytest.raises (ServiceTimeout):
			client.get ("/", deadline=deadline)

		assert (time.monotonic () - start) < (0.5 + SLACK)

		with pytest.raises (ServiceTimeout):
			client.get ("/", deadline=deadline)

	def test_a_connection_that_takes_too_long_is_tried_again_while_there_is_time (self, service, monkeypatch):
		created = service (statuses (200))
		connect = socket.create_connection
		calls = []

		def slow_once (*arguments, **values):
			calls.append (arguments)
			if (len (calls) == 1):
				raise TimeoutError ("timed out")

			return connect (*arguments, **values)

		monkeypatch.setattr (socket, "create_connection", slow_once)

		assert ServiceClient (created.url, timeout=5, connect_timeout=0.2, retries=1, backoff=0.01).get ("/").status == 200
		assert len (calls) == 2

	def test_a_deadline_that_already_ended_does_not_count_for_the_breaker (self, service):
		created = service (statuses (200))
		client = ServiceClient (created.url, timeout=5, breaker=ServiceBreaker (failures=2, seconds=30))

		for _ in range (5):
			with pytest.raises (ServiceTimeout):
				client.get ("/", deadline=service_deadline (-1))

		assert created.requests == []
		assert client.get ("/").status == 200

	def test_the_time_of_the_connection (self):
		# an address that does not answer its connections
		client = ServiceClient ("http://10.255.255.1:81", timeout=5, connect_timeout=0.2, breaker=ServiceBreaker (0))

		start = time.monotonic ()
		with pytest.raises (ServiceError):
			client.get ("/")

		assert (time.monotonic () - start) < (0.2 + SLACK)

class TestRetries:
	@pytest.mark.parametrize ("method", ["GET", "HEAD", "PUT", "DELETE"])
	def test_what_is_the_same_twice_is_sent_again (self, service, method):
		created = service (statuses (503, 502, 504, 200))
		client = ServiceClient (created.url, timeout=5, retries=3, backoff=0.01)

		assert client.request (method, "/").status == 200
		assert len (created.requests) == 4

	@pytest.mark.parametrize ("method", ["POST", "PATCH"])
	def test_a_post_and_a_patch_are_not (self, service, method):
		created = service (statuses (503, 200))
		client = ServiceClient (created.url, timeout=5, retries=3, backoff=0.01)

		assert client.request (method, "/", json={}).status == 503
		assert len (created.requests) == 1

	def test_a_post_with_a_key_is_sent_again_with_the_same_key (self, service):
		created = service (statuses (503, 200))
		client = ServiceClient (created.url, timeout=5, retries=3, backoff=0.01)

		assert client.post ("/", json={"a": 1}, idempotency_key="key-1").status == 200
		assert [header (request, "Idempotency-Key") for request in created.requests] == ["key-1", "key-1"]
		assert created.requests[0].split (b"\r\n\r\n")[1] == created.requests[1].split (b"\r\n\r\n")[1]

	def test_a_conflict_with_retry_after_says_that_the_first_one_still_runs (self, service):
		def answer (connection, request, number):
			headers = {"Retry-After": "0"} if (number < 3) else {}
			connection.sendall (response (409 if (number < 3) else 201, headers=headers))

		created = service (answer)
		client = ServiceClient (created.url, timeout=5, retries=3, backoff=0.01)

		assert client.post ("/", json={}, idempotency_key="key-1").status == 201
		assert len (created.requests) == 3

	def test_a_conflict_is_a_response_without_a_key_or_without_retry_after (self, service):
		created = service (statuses (409, headers={"Retry-After": "0"}))
		client = ServiceClient (created.url, timeout=5, retries=3, backoff=0.01)

		assert client.put ("/").status == 409
		assert len (created.requests) == 1

		other = service (statuses (409))
		assert ServiceClient (other.url, timeout=5, retries=3).post ("/", idempotency_key="k").status == 409
		assert len (other.requests) == 1

	def test_other_errors_are_not_sent_again (self, service):
		created = service (statuses (500))

		assert ServiceClient (created.url, timeout=5, retries=3, backoff=0.01).get ("/").status == 500
		assert len (created.requests) == 1

	def test_the_last_response_is_returned_when_the_retries_end (self, service):
		created = service (statuses (503))

		assert ServiceClient (created.url, timeout=5, retries=2, backoff=0.01).get ("/").status == 503
		assert len (created.requests) == 3

	def test_a_connection_that_fails_is_tried_again (self, service):
		def answer (connection, request, number):
			if (number == 1):
				connection.shutdown (socket.SHUT_RDWR)

			else:
				connection.sendall (response ())

		created = service (answer)

		assert ServiceClient (created.url, timeout=5, retries=1, backoff=0.01).get ("/").status == 200

		other = service (answer)
		with pytest.raises (ServiceError):
			ServiceClient (other.url, timeout=5, retries=1, backoff=0.01).post ("/", json={})

		assert len (other.requests) == 1

	def test_retry_after_is_respected (self, service):
		created = service (statuses (503, 200, headers={"Retry-After": "1"}))
		client = ServiceClient (created.url, timeout=5, retries=1, backoff=0.01)

		start = time.monotonic ()
		assert client.get ("/").status == 200
		assert (time.monotonic () - start) >= 1

	def test_a_retry_after_that_does_not_fit_in_the_time_is_not_waited (self, service):
		created = service (statuses (503, 200, headers={"Retry-After": "30"}))

		start = time.monotonic ()
		assert ServiceClient (created.url, timeout=1, retries=1).get ("/").status == 503
		assert (time.monotonic () - start) < SLACK

	def test_what_is_not_a_response (self, service):
		created = service (lambda connection, request, number: connection.sendall (b"not http\r\n\r\n"))

		with pytest.raises (ServiceError):
			ServiceClient (created.url, timeout=2).get ("/")

class TestBreaker:
	def test_it_opens_after_the_failures_in_a_row_and_answers_at_once (self, service):
		created = service (statuses (503))
		client = ServiceClient (created.url, timeout=5, breaker=ServiceBreaker (failures=3, seconds=0.3))

		assert [client.get ("/").status for _ in range (3)] == [503, 503, 503]

		start = time.monotonic ()
		for _ in range (10):
			with pytest.raises (ServiceUnavailable):
				client.get ("/")

		assert (time.monotonic () - start) < 0.1
		assert len (created.requests) == 3

	def test_after_its_time_one_call_tries_and_closes_it (self, service):
		created = service (statuses (503, 503, 200))
		client = ServiceClient (created.url, timeout=5, breaker=ServiceBreaker (failures=2, seconds=0.2))

		client.get ("/")
		client.get ("/")
		with pytest.raises (ServiceUnavailable):
			client.get ("/")

		time.sleep (0.25)
		assert client.get ("/").status == 200
		assert client.get ("/").status == 200

	def test_the_call_that_tries_and_fails_opens_it_again (self, service):
		created = service (statuses (503))
		client = ServiceClient (created.url, timeout=5, breaker=ServiceBreaker (failures=2, seconds=0.2))

		client.get ("/")
		client.get ("/")
		time.sleep (0.25)

		assert client.get ("/").status == 503
		with pytest.raises (ServiceUnavailable):
			client.get ("/")

		assert len (created.requests) == 3

	def test_a_call_that_can_not_be_sent_does_not_leave_it_open (self, service):
		created = service (statuses (503, 503, 200))
		client = ServiceClient (created.url, timeout=5, breaker=ServiceBreaker (failures=2, seconds=0.2))

		client.get ("/")
		client.get ("/")
		time.sleep (0.25)

		# the one that would try is not sent: another one tries after it
		with pytest.raises (ValueError):
			client.get ("/", headers={"X-Other": "\u20ac"})

		assert client.get ("/").status == 200

	def test_a_response_that_is_too_big_is_not_a_failure_of_the_service (self, service):
		created = service (lambda connection, request, number: connection.sendall (response (200, b"x" * 2000)))
		client = ServiceClient (created.url, timeout=5, retries=3, max_response_size=1000, breaker=ServiceBreaker (failures=2, seconds=30))

		for _ in range (3):
			with pytest.raises (ServiceError) as raised:
				client.get ("/")

			assert not isinstance (raised.value, ServiceUnavailable)

		assert len (created.requests) == 3

	def test_a_retry_that_the_breaker_does_not_allow_returns_the_last_response (self, service):
		created = service (statuses (503))
		client = ServiceClient (created.url, timeout=5, retries=5, backoff=0.01, breaker=ServiceBreaker (failures=2, seconds=30))

		assert client.get ("/").status == 503
		assert len (created.requests) == 2

		with pytest.raises (ServiceUnavailable):
			client.get ("/")

	def test_a_call_that_was_sent_is_not_one_that_the_breaker_denied (self, service):
		created = service (lambda connection, request, number: connection.shutdown (socket.SHUT_RDWR))
		client = ServiceClient (created.url, timeout=5, retries=5, backoff=0.01, breaker=ServiceBreaker (failures=1, seconds=30))

		with pytest.raises (ServiceError) as raised:
			client.get ("/")

		assert not isinstance (raised.value, (ServiceUnavailable, ServiceTimeout))
		assert len (created.requests) == 1

		with pytest.raises (ServiceUnavailable):
			client.get ("/")

	def test_the_same_when_other_calls_open_it_during_the_wait (self, service, monkeypatch):
		created = service (lambda connection, request, number: connection.shutdown (socket.SHUT_RDWR))
		breaker = ServiceBreaker (failures=2, seconds=30)
		client = ServiceClient (created.url, timeout=5, retries=5, breaker=breaker)

		def wait (*arguments) -> bool:
			breaker.failure ()
			return True

		monkeypatch.setattr (client, "wait", wait)

		with pytest.raises (ServiceError) as raised:
			client.get ("/")

		assert not isinstance (raised.value, (ServiceUnavailable, ServiceTimeout))
		assert len (created.requests) == 1

	def test_a_retry_that_it_will_not_allow_is_not_waited (self, service):
		created = service (statuses (503, headers={"Retry-After": "2"}))
		client = ServiceClient (created.url, timeout=5, retries=5, breaker=ServiceBreaker (failures=1, seconds=30))

		start = time.monotonic ()
		assert client.get ("/").status == 503

		assert (time.monotonic () - start) < SLACK
		assert len (created.requests) == 1

	def test_a_retry_after_its_time_is_the_call_that_tries (self, service):
		created = service (statuses (503, 200, headers={"Retry-After": "1"}))
		client = ServiceClient (created.url, timeout=5, retries=1, breaker=ServiceBreaker (failures=1, seconds=0.2))

		assert client.get ("/").status == 200
		assert client.get ("/").status == 200

	def test_only_one_call_tries (self):
		breaker = ServiceBreaker (failures=1, seconds=0.05)
		breaker.failure ()
		time.sleep (0.06)

		assert [breaker.allow () for _ in range (3)] == [SERVICE_BREAKER_PROBE, SERVICE_BREAKER_DENIED, SERVICE_BREAKER_DENIED]

	def test_a_call_that_started_before_it_opened_does_not_end_the_turn_of_the_one_that_tries (self):
		breaker = ServiceBreaker (failures=1, seconds=0.05)
		breaker.failure ()
		time.sleep (0.06)

		assert breaker.allow () == SERVICE_BREAKER_PROBE

		# late results of calls that were sent while it was closed
		breaker.failure (SERVICE_BREAKER_ALLOWED)
		breaker.success (SERVICE_BREAKER_ALLOWED)
		assert breaker.allow () == SERVICE_BREAKER_DENIED

		breaker.success (SERVICE_BREAKER_PROBE)
		assert breaker.allow () == SERVICE_BREAKER_ALLOWED

	def test_what_the_caller_sends_wrong_does_not_open_it (self, service):
		created = service (statuses (200))
		client = ServiceClient (created.url, timeout=5, breaker=ServiceBreaker (failures=2, seconds=30))

		for options in ({"body": {"a": 1}}, {"body": 5}, {"body": [b"a"]}):
			with pytest.raises (ValueError):
				client.post ("/", **options)

		for method in ("GE T", "", "GET\r\nX: 1", None):
			with pytest.raises (ValueError):
				client.request (method, "/")

		with pytest.raises (TypeError):
			client.post ("/", json={1, 2})

		assert created.requests == []
		assert client.get ("/").status == 200

	def test_a_success_starts_the_count_again (self, service):
		created = service (statuses (503, 200, 503, 200))
		client = ServiceClient (created.url, timeout=5, breaker=ServiceBreaker (failures=2, seconds=30))

		assert [client.get ("/").status for _ in range (4)] == [503, 200, 503, 200]

	def test_a_service_that_does_not_listen_opens_it (self):
		listener = socket.create_server ((ADDRESS, 0))
		port = listener.getsockname ()[1]
		listener.close ()

		client = ServiceClient (f"http://{ADDRESS}:{port}", timeout=2, breaker=ServiceBreaker (failures=2, seconds=30))

		for _ in range (2):
			with pytest.raises (ServiceError) as raised:
				client.get ("/")

			assert not isinstance (raised.value, ServiceUnavailable)

		with pytest.raises (ServiceUnavailable):
			client.get ("/")

class TestCerver:
	def test_the_id_and_the_trace_of_the_request_are_sent (self, service):
		created = service (statuses (200))
		other = ServiceClient (created.url, timeout=2)

		def create_service (port: int) -> int:
			cerver = http_cerver_configuration ("calls", port=port, n_threads=4)
			cerver_set_handler_type (cerver, handler_type ())

			http_cerver = http_cerver_get (cerver)
			http_cerver_set_request_id (http_cerver, True)

			@http_group (http_cerver, "api").get ("/call")
			@http_json
			def call (http_receive, request):
				return {"status": other.get ("/inside", request=request).status}

			return cerver

		trace = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"

		with HttpTestClient (create_service) as client:
			result = client.get ("/api/call", headers={"traceparent": trace, "Authorization": "Bearer user"})

			assert result.json () == {"status": 200}
			assert header (created.requests[0], "X-Request-Id") == result.headers["X-Request-Id"]
			assert header (created.requests[0], "traceparent") == trace
			assert header (created.requests[0], "Authorization") is None

			# a trace that can not be a header is not sent, and the call is made
			result = client.get ("/api/call", headers={"traceparent": "\u20ac".encode ("utf-8").decode ("latin-1")})

			assert result.json () == {"status": 200}
			assert header (created.requests[1], "traceparent") is None

	def test_a_client_is_shared_by_many_threads (self, service):
		created = service (statuses (200))
		client = ServiceClient (created.url, timeout=5, connections=4)

		results = []

		def calls () -> None:
			for _ in range (25):
				results.append (client.get ("/").status)

		threads = [threading.Thread (target=calls) for _ in range (8)]
		for thread in threads:
			thread.start ()

		for thread in threads:
			thread.join ()

		assert results == [200] * 200
		assert created.connections <= 8
