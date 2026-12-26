"""What protects a service: its limiters, its health listener and the hidden files of its static paths."""

import http.client
import pytest
import socket
import threading
import time
from contextlib import closing

from cerver import cerver_set_handler_type
from cerver import cerver_set_thpool_n_threads
from cerver import cerver_set_thpool_queue_size
from cerver.http import HTTP_ROUTE_MODIFIER_MULTI_PART
from cerver.http import REQUEST_METHOD_GET
from cerver.http import HttpLimiterKey
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_get_health_port
from cerver.http import http_cerver_is_ready
from cerver.http import http_cerver_limiter_create
from cerver.http import http_cerver_route_register
from cerver.http import http_cerver_set_health_listener
from cerver.http import http_cerver_set_limiter
from cerver.http import http_cerver_set_not_found_handler
from cerver.http import http_cerver_set_uploads_path
from cerver.http import http_cerver_static_path_add
from cerver.http import http_group
from cerver.http import http_group_set_limiter
from cerver.http import http_handler
from cerver.http import http_json
from cerver.http import http_limiter_key
from cerver.http import http_limiter_set_key
from cerver.http import http_limiter_set_max_clients
from cerver.http import http_limiter_set_max_concurrent
from cerver.http import http_limiter_set_rate
from cerver.http import http_multi_part_get_saved_size
from cerver.http import http_multi_part_get_total_wrote
from cerver.http import http_request_get_custom_header_string
from cerver.http import http_request_multi_parts_iter_get_next
from cerver.http import http_request_multi_parts_iter_start
from cerver.http import http_route_create
from cerver.http import http_route_set_limiter
from cerver.http import http_static_path_set_hidden_files
from cerver.testing import HttpTestClient

from handler import handler_type

pytestmark = [pytest.mark.e2e]

ADDRESS = "127.0.0.1"
WAIT_SECONDS = 8

THREADS = 2

STATUS_OK = 200
STATUS_NOT_FOUND = 404
STATUS_TOO_MANY_REQUESTS = 429
STATUS_UNAVAILABLE = 503

# no request comes back during a test
BURST = 3
RATE_MILLISECONDS = 1 << 22

KEY_NAME = "X-Api-Key"
LONG_KEY = "k" * 200

# what a wrong function of a key does, none of them can join its clients in one
BAD_KEYS = ("raises", "exits", "surrogate", "unprintable", "integer", "bytearray")

UPLOAD_SIZE = 5000

# more clients than the ones that a limiter of one client remembers
OTHER_CLIENTS = 32

POLL_SECONDS = 0.05

class UnprintableError (Exception):

	def __repr__ (self) -> str:
		raise RuntimeError ("the repr () failed")

	__str__ = __repr__

def service_create (port: int) -> tuple:
	service = http_cerver_configuration ("protections", port=port, n_threads=THREADS)
	cerver_set_handler_type (service, handler_type ())

	return service, http_cerver_get (service)

def rate_create (http_cerver: int, name: bytes) -> int:
	limiter = http_cerver_limiter_create (http_cerver, name)
	http_limiter_set_rate (limiter, 1, RATE_MILLISECONDS, BURST)

	return limiter

def statuses (client, path: str, n: int, headers: dict | None = None) -> list:
	return [client.get (path, headers=headers).status for _ in range (n)]

def health_get (port: int, path: str) -> int:
	with closing (http.client.HTTPConnection (ADDRESS, port, timeout=WAIT_SECONDS)) as connection:
		connection.request ("GET", path)
		response = connection.getresponse ()
		response.read ()

		return response.status

class TestLimiter:

	@pytest.mark.parametrize ("where", ["cerver", "group", "endpoint"])
	def test_a_client_over_its_rate (self, where):
		def create (port: int) -> int:
			service, http_cerver = service_create (port)
			limiter = rate_create (http_cerver, b"clients")

			group = http_group (http_cerver, "limited")
			handler = http_json (lambda http_receive, request: "ok")
			group.get ("/one") (handler)
			http_group (http_cerver, "free").get ("/one") (handler)

			if (where == "cerver"):
				http_cerver_set_limiter (http_cerver, limiter)

			elif (where == "group"):
				http_group_set_limiter (group.group, limiter)

			else:
				group.get ("/two", limiter=limiter) (handler)

			return service

		path = "/limited/two" if (where == "endpoint") else "/limited/one"
		with HttpTestClient (create) as client:
			assert statuses (client, path, BURST) == [STATUS_OK] * BURST

			response = client.get (path)
			assert response.status == STATUS_TOO_MANY_REQUESTS
			assert int (response.headers["Retry-After"]) > 0

			assert client.get ("/free/one").status == (STATUS_TOO_MANY_REQUESTS if (where == "cerver") else STATUS_OK)

	def test_a_route_of_the_first_api (self):
		def create (port: int) -> int:
			service, http_cerver = service_create (port)

			handler = http_handler (http_json (lambda http_receive, request: "ok"))
			for path in (b"limited", b"free"):
				route = http_route_create (REQUEST_METHOD_GET, path, handler)
				http_cerver_route_register (http_cerver, route)

				if (path == b"limited"):
					http_route_set_limiter (route, rate_create (http_cerver, b"route"))

			return service

		with HttpTestClient (create) as client:
			assert statuses (client, "/limited", BURST + 1) == [STATUS_OK] * BURST + [STATUS_TOO_MANY_REQUESTS]
			assert statuses (client, "/free", BURST + 1) == [STATUS_OK] * (BURST + 1)

	@pytest.mark.parametrize ("max_clients, status", [(1, STATUS_OK), (1 << 10, STATUS_TOO_MANY_REQUESTS)])
	def test_the_clients_that_are_remembered (self, max_clients, status):
		def create (port: int) -> int:
			service, http_cerver = service_create (port)

			limiter = rate_create (http_cerver, b"remembered")
			http_limiter_set_max_clients (limiter, max_clients)
			http_limiter_set_key (limiter, http_limiter_key (
				lambda http_receive, request: http_request_get_custom_header_string (request, KEY_NAME)
			))
			http_cerver_set_limiter (http_cerver, limiter)

			http_group (http_cerver, "api").get ("/") (http_json (lambda http_receive, request: "ok"))

			return service

		with HttpTestClient (create) as client:
			assert statuses (client, "/api/", BURST + 1, {KEY_NAME: "first"})[-1] == STATUS_TOO_MANY_REQUESTS

			# the ones that would be free the soonest are forgotten, so these ones also use all their requests
			for index in range (OTHER_CLIENTS):
				statuses (client, "/api/", BURST, {KEY_NAME: f"other-{index}"})

			assert client.get ("/api/", headers={KEY_NAME: "first"}).status == status

	# an exception that leaves the key is only a warning
	@pytest.mark.filterwarnings ("error::pytest.PytestUnraisableExceptionWarning")
	def test_the_clients_of_a_key (self):
		def key_get (http_receive: int, request: int) -> str | None:
			value = http_request_get_custom_header_string (request, KEY_NAME)
			if (value == "raises"):
				raise RuntimeError ("the key failed")

			if (value == "exits"):
				raise SystemExit (1)

			if (value == "surrogate"):
				raise ValueError ("the key \udcff failed")

			if (value == "unprintable"):
				raise UnprintableError ()

			return {"integer": 1001, "bytearray": bytearray (b"key")}.get (value, value)

		def create (port: int) -> int:
			service, http_cerver = service_create (port)

			limiter = rate_create (http_cerver, b"keys")
			http_limiter_set_max_clients (limiter, 1 << 10)
			http_limiter_set_key (limiter, http_limiter_key (key_get))
			http_cerver_set_limiter (http_cerver, limiter)

			http_group (http_cerver, "api").get ("/") (http_json (lambda http_receive, request: "ok"))

			return service

		limited = [STATUS_OK] * BURST + [STATUS_TOO_MANY_REQUESTS]
		with HttpTestClient (create) as client:
			# two long keys with the same start are two clients
			for key in ("one", "two", LONG_KEY + "a", LONG_KEY + "b"):
				assert statuses (client, "/api/", BURST + 1, {KEY_NAME: key}) == limited

			for headers in ({}, *({KEY_NAME: name} for name in BAD_KEYS)):
				assert statuses (client, "/api/", BURST + 1, headers) == [STATUS_OK] * (BURST + 1)

	def test_the_default_key_again (self):
		def create (port: int) -> int:
			service, http_cerver = service_create (port)

			limiter = rate_create (http_cerver, b"address")

			# with this one no request has a limit
			http_limiter_set_key (limiter, http_limiter_key (lambda http_receive, request: None))
			http_limiter_set_key (limiter, HttpLimiterKey ())
			http_cerver_set_limiter (http_cerver, limiter)

			http_group (http_cerver, "api").get ("/") (http_json (lambda http_receive, request: "ok"))

			return service

		with HttpTestClient (create) as client:
			assert statuses (client, "/api/", BURST + 1)[-1] == STATUS_TOO_MANY_REQUESTS

	def test_a_name_is_used_once (self):
		def create (port: int) -> int:
			service, http_cerver = service_create (port)

			assert http_cerver_limiter_create (http_cerver, b"one")
			assert http_cerver_limiter_create (http_cerver, b"one") is None
			assert http_cerver_limiter_create (http_cerver, b"") is None

			return service

		with HttpTestClient (create):
			pass

class TestBusy:

	def test_the_requests_at_once_and_the_health (self):
		entered, leave = threading.Event (), threading.Event ()
		cervers = []

		def create (port: int) -> int:
			service, http_cerver = service_create (port)
			cervers.append (http_cerver)

			assert http_cerver_set_health_listener (http_cerver, b"not an address", 0) == 1
			assert http_cerver_set_health_listener (http_cerver, None, 0) == 0

			limiter = http_cerver_limiter_create (http_cerver, b"slow")
			http_limiter_set_max_concurrent (limiter, 1)

			def slow (http_receive: int, request: int) -> str:
				entered.set ()
				leave.wait (WAIT_SECONDS)

				return "ok"

			group = http_group (http_cerver, "api")
			http_group_set_limiter (group.group, limiter)
			group.get ("/slow") (http_json (slow))

			return service

		answers = []
		with HttpTestClient (create, timeout=WAIT_SECONDS) as client:
			health_port = http_cerver_get_health_port (cervers[0])
			assert health_port not in (0, client.port)

			thread = threading.Thread (target=lambda: answers.append (client.get ("/api/slow").status))
			thread.start ()

			try:
				assert entered.wait (WAIT_SECONDS)

				response = client.get ("/api/slow")
				assert response.status == STATUS_UNAVAILABLE
				assert int (response.headers["Retry-After"]) > 0

				assert health_get (health_port, "/health") == STATUS_OK
				assert health_get (health_port, "/missing") == STATUS_NOT_FOUND
				assert http_cerver_is_ready (cervers[0]) is True
				assert health_get (health_port, "/ready") == STATUS_OK

			finally:
				leave.set ()
				thread.join ()

			assert answers == [STATUS_OK]

			# the place is free after the response was sent, so the next request can still be rejected
			deadline = time.monotonic () + WAIT_SECONDS
			while (((status := client.get ("/api/slow").status) == STATUS_UNAVAILABLE) and (time.monotonic () < deadline)):
				time.sleep (POLL_SECONDS)

			assert status == STATUS_OK

	def test_a_cerver_without_a_place_is_not_ready (self):
		entered, leave = threading.Event (), threading.Event ()
		cervers = []

		def create (port: int) -> int:
			service, http_cerver = service_create (port)
			cerver_set_thpool_n_threads (service, 1)
			cerver_set_thpool_queue_size (service, 1)
			cervers.append (http_cerver)

			assert http_cerver_get_health_port (http_cerver) == 0
			assert http_cerver_set_health_listener (http_cerver, ADDRESS.encode ("utf-8"), 0) == 0

			@http_group (http_cerver, "api").get ("/slow")
			@http_json
			def slow_handler (http_receive: int, request: int) -> str:
				entered.set ()
				leave.wait (WAIT_SECONDS)

				return "ok"

			return service

		def is_ready_wait (expected: bool) -> bool:
			deadline = time.monotonic () + WAIT_SECONDS
			while ((http_cerver_is_ready (cervers[0]) != expected) and (time.monotonic () < deadline)):
				time.sleep (POLL_SECONDS)

			return http_cerver_is_ready (cervers[0]) == expected

		request = b"GET /api/slow HTTP/1.1\r\nHost: localhost\r\n\r\n"
		with HttpTestClient (create, timeout=WAIT_SECONDS) as client:
			health_port = http_cerver_get_health_port (cervers[0])
			assert is_ready_wait (True)

			with (
				socket.create_connection ((ADDRESS, client.port), timeout=WAIT_SECONDS) as working,
				socket.create_connection ((ADDRESS, client.port), timeout=WAIT_SECONDS) as queued
			):
				try:
					working.sendall (request)
					assert entered.wait (WAIT_SECONDS)
					queued.sendall (request)

					assert is_ready_wait (False)
					assert health_get (health_port, "/ready") == STATUS_UNAVAILABLE
					assert health_get (health_port, "/health") == STATUS_OK

				finally:
					leave.set ()

				for connection in (working, queued):
					assert connection.recv (1 << 10).startswith (b"HTTP/1.1 200")

			assert is_ready_wait (True)
			assert health_get (health_port, "/ready") == STATUS_OK

class TestHiddenFiles:

	@pytest.mark.parametrize ("served", [False, True])
	def test_the_files_that_start_with_a_dot (self, tmp_path, served):
		(tmp_path / ".git").mkdir ()
		(tmp_path / ".well-known").mkdir ()
		for name in ("index.txt", ".env", ".git/config", ".well-known/security.txt"):
			(tmp_path / name).write_text (name)

		def create (port: int) -> int:
			service, http_cerver = service_create (port)

			static_path = http_cerver_static_path_add (http_cerver, str (tmp_path).encode ("utf-8"))
			http_cerver_set_not_found_handler (http_cerver)
			if (served):
				http_static_path_set_hidden_files (static_path, True)

			return service

		hidden = STATUS_OK if (served) else STATUS_NOT_FOUND
		with HttpTestClient (create) as client:
			for name, status in (
				("index.txt", STATUS_OK), (".well-known/security.txt", STATUS_OK), (".env", hidden), (".git/config", hidden)
			):
				response = client.get (f"/{name}")

				assert response.status == status, name
				assert (response.text () == name) == (status == STATUS_OK)

class TestSavedSize:

	def test_the_size_of_a_file (self, tmp_path):
		def create (port: int) -> int:
			service, http_cerver = service_create (port)
			http_cerver_set_uploads_path (http_cerver, str (tmp_path).encode ("utf-8"))

			@http_group (http_cerver, "api").post ("/files", modifier=HTTP_ROUTE_MODIFIER_MULTI_PART)
			@http_json
			def files_handler (http_receive: int, request: int) -> list:
				assert http_request_multi_parts_iter_start (request)
				part = http_request_multi_parts_iter_get_next (request)

				return [http_multi_part_get_saved_size (part), http_multi_part_get_total_wrote (part)]

			return service

		with HttpTestClient (create) as client:
			response = client.upload ("/api/files", {"file": ("a.bin", b"x" * UPLOAD_SIZE)})

			assert response.json () == [UPLOAD_SIZE, UPLOAD_SIZE]
