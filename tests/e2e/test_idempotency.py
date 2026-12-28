"""Requests that never run twice, with a real cerver and a real Redis: what decides is that the handler of a key runs
once, with two requests at the same time, with the process dead in the middle, with Redis down and with a response
that is too big to be kept.

The Redis is of these tests, started here in its own port; without its binary they fail, they are not skipped.
"""

import asyncio
import functools
import hashlib
import http.client
import json
import os
import pytest
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import redis

from cerver import cerver_set_handler_type
from cerver.callbacks import callback_wrap
from cerver.http import HTTP_CONTENT_TYPE_TXT
from cerver.http import HTTP_IDEMPOTENCY_KEY_REQUIRED
from cerver.http import HTTP_IDEMPOTENCY_MAX_SIZE
from cerver.http import HTTP_IDEMPOTENCY_OTHER_REQUEST
from cerver.http import HTTP_IDEMPOTENCY_RUNNING
from cerver.http import HTTP_IDEMPOTENCY_UNAVAILABLE
from cerver.http import HTTP_MIDDLEWARE_RESULT_CONTINUE
from cerver.http import HTTP_MIDDLEWARE_RESULT_STOP
from cerver.http import HTTP_ROUTE_AUTH_TYPE_CUSTOM
from cerver.http import HTTP_ROUTE_MODIFIER_MULTI_PART
from cerver.http import HTTP_STATUS_ALREADY_REPORTED
from cerver.http import HTTP_STATUS_BAD_REQUEST
from cerver.http import HTTP_STATUS_CONFLICT
from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HTTP_STATUS_FORBIDDEN
from cerver.http import HTTP_STATUS_INTERNAL_SERVER_ERROR
from cerver.http import HTTP_STATUS_NOT_FOUND
from cerver.http import HTTP_STATUS_OK
from cerver.http import HTTP_STATUS_PAYLOAD_TOO_LARGE
from cerver.http import HTTP_STATUS_SERVICE_UNAVAILABLE
from cerver.http import HTTP_STATUS_TOO_MANY_REQUESTS
from cerver.http import HTTP_STATUS_UNAUTHORIZED
from cerver.http import HTTP_STATUS_UNPROCESSABLE_ENTITY
from cerver.http import HttpAuthenticationHandler
from cerver.http import HttpError
from cerver.http import HttpIdempotency
from cerver.http import HttpIdempotencyMemoryStore
from cerver.http import HttpIdempotencyRedisStore
from cerver.http import HttpJson
from cerver.http import HttpResult
from cerver.http import HttpSchema
from cerver.http import SignatureKeys
from cerver.http import http_body
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_limiter_create
from cerver.http import http_cerver_set_uploads_path
from cerver.http import http_group
from cerver.http import http_group_set_auth
from cerver.http import http_group_set_authentication_handler
from cerver.http import http_limiter_key
from cerver.http import http_limiter_set_key
from cerver.http import http_limiter_set_rate
from cerver.http import http_query
from cerver.http import http_request_body_stream
from cerver.http import http_request_get_custom_header_string
from cerver.http import http_response_json_send
from cerver.http import http_response_stream_send
from cerver.http import http_signed_request
from cerver.http import http_signed_url
from cerver.http import signed_request_headers
from cerver.testing import HttpTestClient

from conftest import output
from conftest import start
from conftest import stop
from conftest import wait_listening
from handler import handler_type

pytestmark = [pytest.mark.e2e]

ADDRESS = "127.0.0.1"

REDIS_PORT = 6396
REDIS_READY_SECONDS = 8

ONCE_SCRIPT = Path (__file__).parent / "once.py"
ONCE_PORT = 8094
ONCE_RESERVE_SECONDS = 1.5
ONCE_EXIT_CODE = 7

USER_HEADER = "X-User"

REJECT_HEADER = "X-Reject"
SMALL_BODY = 64

# one request of each value of the header, for the whole run of the tests
RATE_HEADER = "X-Rate"
RATE_MILLISECONDS = 3600 * 1000

# how long the end of a request that already has its response is waited for
FREE_SECONDS = 4
POLL_SECONDS = 0.01

SIGNATURES = SignatureKeys ({"2026-12": b"s" * 32})

SHORT_RESERVE_SECONDS = 0.3

# the largest body of the handler that reads it by pieces
PIECES_MAX_SIZE = 1 << 10
SLOW_SECONDS = 0.4

BIG_SIZE = HTTP_IDEMPOTENCY_MAX_SIZE + 1

runs = []
runs_lock = threading.Lock ()
started = threading.Event ()

class LostReplyClient:
	"""A client of Redis whose first SET reaches Redis and whose reply is lost."""

	def __init__ (self, client):
		self.client = client
		self.lost = False

	def set (self, *arguments, **values):
		result = self.client.set (*arguments, **values)
		if (not self.lost):
			self.lost = True
			raise redis.TimeoutError ("the reply was lost")

		return result

	def get (self, *arguments):
		return self.client.get (*arguments)

	def eval (self, *arguments):
		return self.client.eval (*arguments)

class RetryClient (LostReplyClient):
	"""A client of Redis that sends its SET twice, like one with its own retries: the second one finds its own value."""

	def set (self, *arguments, **values):
		self.client.set (*arguments, **values)
		return self.client.set (*arguments, **values)

class FlakyStore (HttpIdempotencyMemoryStore):
	"""A store whose first try to keep each response fails."""

	def __init__ (self):
		super ().__init__ ()
		self.failed = set ()

	def complete (self, key, reserved, value, seconds):
		if (key not in self.failed):
			self.failed.add (key)
			raise ConnectionError ("the store did not answer")

		return super ().complete (key, reserved, value, seconds)

class BrokenStore (HttpIdempotencyMemoryStore):
	"""A store that does not answer after its reservation: what a Redis that goes down in the middle does."""

	def complete (self, key, reserved, value, seconds):
		raise ConnectionError ("the store is down")

def scope (request):
	return http_request_get_custom_header_string (request, USER_HEADER)

def rejects (request) -> bool:
	return http_request_get_custom_header_string (request, REJECT_HEADER) is not None

def authenticate (http_receive, request) -> int:
	return int (rejects (request))

def permission (http_receive, request) -> int:
	"""A middleware that answers a request without calling its handler."""
	result = HTTP_MIDDLEWARE_RESULT_CONTINUE

	if (rejects (request)):
		http_response_json_send (http_receive, HTTP_STATUS_FORBIDDEN, {"error": "No permission!"})
		result = HTTP_MIDDLEWARE_RESULT_STOP

	return result

class ItemInput (HttpSchema):
	name: str

class ItemNew (HttpSchema):
	title: str

class ItemQuery (HttpSchema):
	limit: int = 1

def ran (name: str) -> int:
	with runs_lock:
		runs.append (name)
		return len (runs)

async def answered_later () -> dict:
	return {"answered": True}

def create (http_cerver, prefix: str, store, **options) -> None:
	"""Adds the routes of the tests with the protection of a store."""
	once = HttpJson (once=HttpIdempotency (store, scope=scope, **options))
	api = http_group (http_cerver, prefix)

	@api.post ("/items")
	@once
	def item_create (http_receive, request):
		return HttpResult ({"run": ran ("create")}, HTTP_STATUS_CREATED, {"Location": "/items/1", "Set-Cookie": ["a=1", "b=2"]})

	@api.put ("/items/:id")
	@once
	def item_update (http_receive, request):
		return {"run": ran ("update")}

	@api.post ("/slow")
	@once
	def slow (http_receive, request):
		number = ran ("slow")
		started.set ()
		time.sleep (SLOW_SECONDS)
		return {"run": number}

	@api.post ("/missing")
	@once
	def missing (http_receive, request):
		ran ("missing")
		raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

	@api.post ("/broken")
	@once
	def broken (http_receive, request):
		ran ("broken")
		raise RuntimeError ("the handler failed")

	@api.post ("/unavailable")
	@once
	def unavailable (http_receive, request):
		ran ("unavailable")
		return HttpResult ({"error": "later"}, HTTP_STATUS_SERVICE_UNAVAILABLE)

	@api.post ("/big")
	@once
	def big (http_receive, request):
		ran ("big")
		return "x" * BIG_SIZE

	@api.post ("/stream")
	@once
	def stream (http_receive, request):
		ran ("stream")
		http_response_stream_send (http_receive, iter ([b"one", b"two"]), content_type=HTTP_CONTENT_TYPE_TXT)

	@api.post ("/stream-error")
	@once
	def stream_error (http_receive, request):
		ran ("stream-error")
		http_response_stream_send (http_receive, iter ([b"one", b"two"]), content_type=HTTP_CONTENT_TYPE_TXT)
		raise RuntimeError ("after its response")

	private = http_group (http_cerver, f"{prefix}-private")
	http_group_set_auth (private.group, HTTP_ROUTE_AUTH_TYPE_CUSTOM)
	http_group_set_authentication_handler (private.group, callback_wrap (authenticate, HttpAuthenticationHandler))

	@private.post ("/items")
	@once
	def private_create (http_receive, request):
		return {"run": ran ("private")}

	@api.post ("/permission", before=(permission, ))
	@once
	def permission_create (http_receive, request):
		return {"run": ran ("permission")}

	@api.post ("/small", max_body_size=SMALL_BODY)
	@once
	def small (http_receive, request):
		return {"run": ran ("small")}

	limiter = http_cerver_limiter_create (http_cerver, prefix.encode ("utf-8"))
	http_limiter_set_rate (limiter, 1, RATE_MILLISECONDS, 1)
	http_limiter_set_key (limiter, http_limiter_key (lambda http_receive, request: http_request_get_custom_header_string (request, RATE_HEADER)))

	@api.post ("/limited", limiter=limiter)
	@once
	def limited (http_receive, request):
		return {"run": ran ("limited")}

	@api.post ("/schema")
	@once
	@http_body (ItemInput)
	@http_query (ItemQuery)
	def schema (http_receive, request, body: ItemInput, query: ItemQuery):
		return {"run": ran ("schema")}

	@http_body (ItemInput)
	def item_checked (http_receive, request, body: ItemInput):
		return {"name": body.name}

	@http_signed_request (SIGNATURES)
	def item_signed (http_receive, request):
		return {}

	@http_body (ItemInput)
	def version_old (http_receive, request, body: ItemInput):
		return {"run": ran ("versions")}

	@http_body (ItemNew)
	def version_new (http_receive, request, body: ItemNew):
		return {"run": ran ("new")}

	@api.post ("/versions")
	@once
	@functools.wraps (version_old)
	def versions (http_receive, request):
		try:
			result = version_new (http_receive, request)

		except HttpError:
			result = version_old (http_receive, request)

		return result

	@api.post ("/fallback")
	@once
	@functools.wraps (version_new)
	def fallback (http_receive, request):
		try:
			result = version_new (http_receive, request)

		except HttpError:
			result = {"run": ran ("fallback")}

		return result

	@api.post ("/batch/caught")
	@once
	def batch_caught (http_receive, request):
		number = ran ("batch")

		try:
			item_checked (http_receive, request)

		except HttpError:
			pass

		return {"run": number}

	@api.post ("/batch/raised")
	@once
	@http_query (ItemQuery)
	def batch_raised (http_receive, request, query: ItemQuery):
		ran ("batch")
		return item_checked (http_receive, request)

	@api.post ("/batch/signed")
	@once
	def batch_signed (http_receive, request):
		ran ("batch")
		return item_signed (http_receive, request)

	@api.post ("/signed-first")
	@http_signed_request (SIGNATURES)
	@once
	def signed_first (http_receive, request):
		return {"run": ran ("signed-first")}

	@api.post ("/uploads", modifier=HTTP_ROUTE_MODIFIER_MULTI_PART)
	@once
	def upload (http_receive, request):
		return {"run": ran ("upload")}

	@api.post ("/pieces/parts", modifier=HTTP_ROUTE_MODIFIER_MULTI_PART, body_streaming=True)
	@once
	def pieces_parts (http_receive, request):
		return {"run": ran ("parts"), "length": sum (len (piece) for piece in http_request_body_stream (request))}

	@api.post ("/adapter")
	@once
	@functools.wraps (answered_later)
	def adapter (http_receive, request):
		ran ("adapter")

		return asyncio.run (answered_later ())

	@api.post ("/coroutine/result")
	@HttpJson (once=once.once, encode=str)
	def coroutine_result (http_receive, request):
		ran ("coroutine")

		return HttpResult (answered_later ())

	@api.post ("/coroutine")
	@HttpJson (once=once.once, encode=str)
	def coroutine (http_receive, request):
		ran ("coroutine")

		return answered_later ()

	@api.post ("/pieces", body_streaming=True, max_body_size=PIECES_MAX_SIZE)
	@once
	def pieces (http_receive, request):
		return {"run": ran ("pieces"), "length": sum (len (piece) for piece in http_request_body_stream (request))}

@pytest.fixture (scope="module")
def redis_server (tmp_path_factory):
	binary = shutil.which ("redis-server")
	assert binary is not None, "these tests need the redis-server of the image of the tests"

	# the runtime of the sanitizers is preloaded for python, and redis does not start with it
	environment = {name: value for name, value in os.environ.items () if (name != "LD_PRELOAD")}

	process = subprocess.Popen (
		[binary, "--port", str (REDIS_PORT), "--bind", ADDRESS, "--save", "", "--appendonly", "no"],
		cwd=tmp_path_factory.mktemp ("redis"), env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
	)

	client = redis.Redis (host=ADDRESS, port=REDIS_PORT, socket_timeout=1)

	deadline = time.monotonic () + REDIS_READY_SECONDS
	ready = False
	while ((not ready) and (time.monotonic () < deadline)):
		try:
			ready = client.ping ()

		except redis.RedisError:
			time.sleep (0.05)

	assert ready, "the redis of the tests did not start"

	yield client

	process.terminate ()
	process.wait (timeout=REDIS_READY_SECONDS)

@pytest.fixture (scope="module")
def client (redis_server, tmp_path_factory):
	closed = socket.create_server ((ADDRESS, 0))
	down_port = closed.getsockname ()[1]
	closed.close ()

	down = redis.Redis (host=ADDRESS, port=down_port, socket_timeout=0.2, socket_connect_timeout=0.2)
	uploads = tmp_path_factory.mktemp ("uploads")

	def create_service (port: int) -> int:
		service = http_cerver_configuration ("idempotency", port=port, n_threads=8)
		cerver_set_handler_type (service, handler_type ())

		http_cerver = http_cerver_get (service)
		http_cerver_set_uploads_path (http_cerver, str (uploads).encode ("utf-8"))

		create (http_cerver, "memory", HttpIdempotencyMemoryStore ())
		create (http_cerver, "redis", HttpIdempotencyRedisStore (redis_server))
		create (http_cerver, "short", HttpIdempotencyRedisStore (redis_server), reserve_seconds=SHORT_RESERVE_SECONDS)
		create (http_cerver, "expires", HttpIdempotencyRedisStore (redis_server), ttl=SHORT_RESERVE_SECONDS)
		create (http_cerver, "optional", HttpIdempotencyRedisStore (redis_server), required=False)
		create (http_cerver, "down", HttpIdempotencyRedisStore (down))
		create (http_cerver, "unprotected", HttpIdempotencyRedisStore (down), unprotected=True)
		create (http_cerver, "half", BrokenStore ())
		create (http_cerver, "flaky", FlakyStore ())
		create (http_cerver, "lost", HttpIdempotencyRedisStore (LostReplyClient (redis_server)))
		create (http_cerver, "retry", HttpIdempotencyRedisStore (RetryClient (redis_server)))

		return service

	with HttpTestClient (create_service) as test_client:
		yield test_client

@pytest.fixture (autouse=True)
def records ():
	runs.clear ()
	started.clear ()

keys = iter (range (1, 1 << 30))

def headers (key: str | None = None, user: str | None = "ana") -> dict:
	result = {"Idempotency-Key": key or f"key-{next (keys)}"}
	if (user is not None):
		result[USER_HEADER] = user

	return result

def same (first, second) -> bool:
	"""Returns if two responses are the same one: status, body and the headers that the handler set."""
	names = ("Content-Type", "Location", "Set-Cookie")

	return (
		(first.status == second.status) and (first.body == second.body) and
		all (first.headers.get_all (name) == second.headers.get_all (name) for name in names)
	)

def post_ended (client, path: str, **request):
	"""Sends a request whose key was used by one that sent its own response, just before what happened to its key is kept."""
	deadline = time.monotonic () + FREE_SECONDS

	response = client.post (path, **request)
	while ((response.status == HTTP_STATUS_CONFLICT) and (time.monotonic () < deadline)):
		time.sleep (POLL_SECONDS)
		response = client.post (path, **request)

	return response

def chunked (port: int, path: str, body: bytes, sent: dict) -> int:
	"""Returns the status of a POST whose body goes in one chunk, without its length."""
	connection = http.client.HTTPConnection (ADDRESS, port, timeout=REDIS_READY_SECONDS)

	try:
		connection.request ("POST", path, body=iter ([body]), headers=sent)

		return connection.getresponse ().status

	finally:
		connection.close ()

STORES = ["memory", "redis"]

@pytest.mark.parametrize ("prefix", STORES)
class TestOnce:
	def test_a_repeated_request_gets_the_same_response_and_does_not_run (self, client, prefix):
		sent = headers ()

		first = client.post (f"/{prefix}/items", json={"name": "one"}, headers=sent)
		second = client.post (f"/{prefix}/items", json={"name": "one"}, headers=sent)
		third = client.post (f"/{prefix}/items", json={"name": "one"}, headers=sent)

		assert first.status == HTTP_STATUS_CREATED
		assert first.headers.get_all ("Set-Cookie") == ["a=1", "b=2"]
		assert same (first, second) and same (first, third)
		assert runs == ["create"]

	def test_another_key_runs_again (self, client, prefix):
		first = client.post (f"/{prefix}/items", json={}, headers=headers ())
		second = client.post (f"/{prefix}/items", json={}, headers=headers ())

		assert first.json ()["run"] != second.json ()["run"]
		assert runs == ["create", "create"]

	def test_two_users_with_the_same_key_never_share_a_response (self, client, prefix):
		key = f"shared-{next (keys)}"

		ana = client.post (f"/{prefix}/items", json={}, headers=headers (key, "ana"))
		eva = client.post (f"/{prefix}/items", json={}, headers=headers (key, "eva"))

		assert ana.json ()["run"] != eva.json ()["run"]
		assert runs == ["create", "create"]

		assert same (ana, client.post (f"/{prefix}/items", json={}, headers=headers (key, "ana")))
		assert same (eva, client.post (f"/{prefix}/items", json={}, headers=headers (key, "eva")))
		assert runs == ["create", "create"]

	def test_a_request_without_who_it_is_of_is_rejected (self, client, prefix):
		response = client.post (f"/{prefix}/items", json={}, headers=headers (user=None))

		assert response.status == HTTP_STATUS_FORBIDDEN
		assert runs == []

	def test_the_key_is_of_its_method_and_its_path (self, client, prefix):
		sent = headers ()

		assert client.put (f"/{prefix}/items/1", json={}, headers=sent).status == HTTP_STATUS_OK
		assert client.put (f"/{prefix}/items/2", json={}, headers=sent).status == HTTP_STATUS_OK
		assert client.post (f"/{prefix}/items", json={}, headers=sent).status == HTTP_STATUS_CREATED
		assert runs == ["update", "update", "create"]

	def test_a_request_without_a_key_is_a_400 (self, client, prefix):
		for sent in ({USER_HEADER: "ana"}, {USER_HEADER: "ana", "Idempotency-Key": ""}, headers ("k" * 256)):
			response = client.post (f"/{prefix}/items", json={}, headers=sent)

			assert (response.status, response.json ()) == (HTTP_STATUS_BAD_REQUEST, HTTP_IDEMPOTENCY_KEY_REQUIRED)

		assert runs == []

	def test_the_same_key_with_another_request_is_a_422 (self, client, prefix):
		sent = headers ()
		path = f"/{prefix}/items"

		assert client.post (path, json={"name": "one"}, headers=sent).status == HTTP_STATUS_CREATED

		for response in (
			client.post (path, json={"name": "two"}, headers=sent),
			client.post (path + "?a=1", json={"name": "one"}, headers=sent),
			client.post (path, headers=sent)
		):
			assert (response.status, response.json ()) == (HTTP_STATUS_UNPROCESSABLE_ENTITY, HTTP_IDEMPOTENCY_OTHER_REQUEST)

		assert runs == ["create"]

	def test_two_requests_at_the_same_time_run_once (self, client, prefix):
		sent = headers ()
		responses = []

		def send () -> None:
			responses.append (client.post (f"/{prefix}/slow", json={}, headers=sent))

		threads = [threading.Thread (target=send) for _ in range (6)]
		for thread in threads:
			thread.start ()

		for thread in threads:
			thread.join ()

		assert runs == ["slow"]
		assert sorted (response.status for response in responses) == [HTTP_STATUS_OK] + [HTTP_STATUS_CONFLICT] * 5

		for response in responses:
			if (response.status == HTTP_STATUS_CONFLICT):
				assert response.json () == HTTP_IDEMPOTENCY_RUNNING
				assert response.headers["Retry-After"] == "1"

		done = client.post (f"/{prefix}/slow", json={}, headers=sent)
		assert (done.status, done.json ()) == (HTTP_STATUS_OK, {"run": 1})
		assert runs == ["slow"]

	def test_a_client_error_is_kept (self, client, prefix):
		sent = headers ()

		first = client.post (f"/{prefix}/missing", json={}, headers=sent)
		second = client.post (f"/{prefix}/missing", json={}, headers=sent)

		assert first.status == HTTP_STATUS_NOT_FOUND
		assert same (first, second)
		assert runs == ["missing"]

	@pytest.mark.parametrize ("route, status", [
		("broken", HTTP_STATUS_INTERNAL_SERVER_ERROR), ("unavailable", HTTP_STATUS_SERVICE_UNAVAILABLE)
	])
	def test_a_server_error_is_not_kept_and_its_key_is_free (self, client, prefix, route, status):
		sent = headers ()

		assert client.post (f"/{prefix}/{route}", json={}, headers=sent).status == status
		assert client.post (f"/{prefix}/{route}", json={}, headers=sent).status == status
		assert runs == [route, route]

	def test_of_a_response_that_is_too_big_only_that_it_ended_is_kept (self, client, prefix):
		sent = headers ()

		first = client.post (f"/{prefix}/big", json={}, headers=sent)
		second = client.post (f"/{prefix}/big", json={}, headers=sent)

		assert (first.status, len (first.body)) == (HTTP_STATUS_OK, BIG_SIZE + 2)
		assert (second.status, second.body) == (HTTP_STATUS_ALREADY_REPORTED, b"")
		assert runs == ["big"]

	def test_of_a_response_that_its_handler_sent_only_that_it_ended_is_kept (self, client, prefix):
		sent = headers ()

		first = client.post (f"/{prefix}/stream", json={}, headers=sent)
		second = post_ended (client, f"/{prefix}/stream", json={}, headers=sent)

		assert (first.status, first.body) == (HTTP_STATUS_OK, b"onetwo")
		assert (second.status, second.body) == (HTTP_STATUS_ALREADY_REPORTED, b"")
		assert runs == ["stream"]

	def test_a_handler_that_fails_after_its_own_response_does_not_run_again (self, client, prefix):
		sent = headers ()

		first = client.post (f"/{prefix}/stream-error", json={}, headers=sent)
		second = post_ended (client, f"/{prefix}/stream-error", json={}, headers=sent)

		assert (first.status, first.body) == (HTTP_STATUS_OK, b"onetwo")
		assert (second.status, second.body) == (HTTP_STATUS_ALREADY_REPORTED, b"")
		assert runs == ["stream-error"]

	@pytest.mark.parametrize ("path, name, status", [
		("-private/items", "private", HTTP_STATUS_UNAUTHORIZED), ("/permission", "permission", HTTP_STATUS_FORBIDDEN)
	])
	def test_a_request_that_is_not_let_in_does_not_use_its_key (self, client, prefix, path, name, status):
		sent = headers ()

		assert client.post (f"/{prefix}{path}", json={}, headers={**sent, REJECT_HEADER: "1"}).status == status
		assert runs == []

		assert client.post (f"/{prefix}{path}", json={}, headers=sent).json () == {"run": 1}
		assert client.post (f"/{prefix}{path}", json={}, headers=sent).json () == {"run": 1}
		assert runs == [name]

	def test_a_body_that_is_too_big_does_not_use_its_key (self, client, prefix):
		sent = headers ()

		assert client.post (f"/{prefix}/small", body=b"x" * (SMALL_BODY + 1), headers=sent).status == HTTP_STATUS_PAYLOAD_TOO_LARGE
		assert client.post (f"/{prefix}/small", body=b"x", headers=sent).json () == {"run": 1}
		assert runs == ["small"]

	def test_a_request_over_the_rate_of_its_client_does_not_use_its_key (self, client, prefix):
		sent = headers ()
		path = f"/{prefix}/limited"
		full, free = {RATE_HEADER: f"full-{next (keys)}"}, {RATE_HEADER: f"free-{next (keys)}"}

		assert client.post (path, json={}, headers={**headers (), **full}).json () == {"run": 1}
		assert client.post (path, json={}, headers={**sent, **full}).status == HTTP_STATUS_TOO_MANY_REQUESTS
		assert client.post (path, json={}, headers={**sent, **free}).json () == {"run": 2}
		assert runs == ["limited", "limited"]

	@pytest.mark.parametrize ("path, body", [("/schema", {"name": 5}), ("/schema?limit=x", {"name": "one"})])
	def test_data_that_its_schema_rejects_does_not_use_its_key (self, client, prefix, path, body):
		sent = headers ()

		assert client.post (f"/{prefix}{path}", json=body, headers=sent).status == HTTP_STATUS_BAD_REQUEST
		assert runs == []

		# the client corrects it and keeps the key of its operation
		assert client.post (f"/{prefix}/schema", json={"name": "one"}, headers=sent).json () == {"run": 1}
		assert client.post (f"/{prefix}/schema", json={"name": "one"}, headers=sent).json () == {"run": 1}
		assert runs == ["schema"]

	@pytest.mark.parametrize ("route, status", [
		("caught", HTTP_STATUS_OK), ("raised", HTTP_STATUS_BAD_REQUEST), ("signed", HTTP_STATUS_FORBIDDEN)
	])
	def test_what_rejects_inside_a_handler_that_ran_does_not_free_its_key (self, client, prefix, route, status):
		sent = headers ()

		assert client.post (f"/{prefix}/batch/{route}", json={}, headers=sent).status == status

		# of a response that was sent by itself only that it ended is kept
		again = HTTP_STATUS_ALREADY_REPORTED if (route == "signed") else status
		assert post_ended (client, f"/{prefix}/batch/{route}", json={}, headers=sent).status == again
		assert runs == ["batch"]

	@pytest.mark.parametrize ("route", ["versions", "fallback"])
	def test_a_rejection_that_the_application_answers_in_its_way_uses_the_key (self, client, prefix, route):
		sent = headers ()

		for _ in range (2):
			response = client.post (f"/{prefix}/{route}", json={"name": "one"}, headers=sent)
			assert (response.status, response.json ()) == (HTTP_STATUS_OK, {"run": 1})

		assert runs == [route]

	@pytest.mark.parametrize ("route", ["signed-first"])
	def test_a_request_whose_signature_is_rejected_does_not_use_its_key (self, client, prefix, route):
		sent = headers ()
		path = f"/{prefix}/{route}"

		old = client.post (path, body=b"{}", headers={**sent, **signed_request_headers (SIGNATURES, "POST", path, body=b"{}", now=1)})
		assert (old.status, runs) == (HTTP_STATUS_FORBIDDEN, [])

		# the client signs it again, with the same key: it is the first one that runs
		sent.update (signed_request_headers (SIGNATURES, "POST", path, body=b"{}"))

		first = post_ended (client, path, body=b"{}", headers=sent)
		second = client.post (path, body=b"{}", headers=sent)

		assert (first.status, first.json ()) == (HTTP_STATUS_OK, {"run": 1})
		assert same (first, second)
		assert runs == [route]

	def test_the_signature_above_is_checked_before_the_response_that_was_kept (self, client, prefix):
		sent = headers ()
		path = f"/{prefix}/signed-first"

		signed = {**sent, **signed_request_headers (SIGNATURES, "POST", path, body=b"{}")}
		assert client.post (path, body=b"{}", headers=signed).status == HTTP_STATUS_OK

		assert client.post (path, body=b"{}", headers=sent).status == HTTP_STATUS_FORBIDDEN
		assert runs == ["signed-first"]

	def test_who_it_is_of_is_not_an_empty_text (self, client, prefix):
		response = client.post (f"/{prefix}/items", json={}, headers=headers (user=""))

		assert response.status == HTTP_STATUS_FORBIDDEN
		assert runs == []

	def test_a_file_and_a_value_that_is_its_hash_are_not_the_same_upload (self, client, prefix):
		sent = headers ()
		path = f"/{prefix}/uploads"
		digest = hashlib.sha256 (b"one").hexdigest ()

		assert client.upload (path, {"file": ("a.txt", b"one")}, headers=sent).status == HTTP_STATUS_OK
		assert client.upload (path, {}, values={"file": digest}, headers=sent).status == HTTP_STATUS_UNPROCESSABLE_ENTITY
		assert runs == ["upload"]

	def test_an_upload_is_told_by_its_values_and_its_files (self, client, prefix):
		sent = headers ()
		path = f"/{prefix}/uploads"

		first = client.upload (path, {"file": ("a.txt", b"one")}, values={"name": "a"}, headers=sent)
		again = client.upload (path, {"file": ("a.txt", b"one")}, values={"name": "a"}, headers=sent)

		assert first.status == HTTP_STATUS_OK
		assert same (first, again)

		for files, values in (
			({"file": ("a.txt", b"two")}, {"name": "a"}), ({"file": ("a.txt", b"one")}, {"name": "b"}),
			({"other": ("a.txt", b"one")}, {"name": "a"})
		):
			assert client.upload (path, files, values=values, headers=sent).status == HTTP_STATUS_UNPROCESSABLE_ENTITY

		assert runs == ["upload"]

	def test_a_body_by_pieces_is_told_by_its_length (self, client, prefix):
		sent = headers ()
		path = f"/{prefix}/pieces"

		first = client.post (path, body=b"one", headers=sent)
		again = client.post (path, body=b"one", headers=sent)

		assert (first.status, first.json ()) == (HTTP_STATUS_OK, {"run": 1, "length": 3})
		assert same (first, again)
		assert client.post (path, body=b"other", headers=sent).status == HTTP_STATUS_UNPROCESSABLE_ENTITY
		assert runs == ["pieces"]

	def test_the_parts_that_are_read_by_pieces_are_told_by_their_length (self, client, prefix):
		runs.clear ()
		sent = {**headers (), "Content-Type": "multipart/form-data; boundary=limit"}

		statuses = []
		for value in ("one", "one", "another"):
			body = f'--limit\r\nContent-Disposition: form-data; name="a"\r\n\r\n{value}\r\n--limit--\r\n'
			statuses.append (client.post (f"/{prefix}/pieces/parts", body=body, headers=sent).status)

		assert statuses == [HTTP_STATUS_OK, HTTP_STATUS_OK, HTTP_STATUS_UNPROCESSABLE_ENTITY]
		assert runs == ["parts"]

	@pytest.mark.parametrize ("path", ["coroutine", "coroutine/result"])
	def test_what_has_to_be_awaited_is_not_kept (self, client, prefix, path):
		runs.clear ()
		sent = headers ()

		statuses = [client.post (f"/{prefix}/{path}", json={}, headers=sent).status for _ in range (2)]

		assert statuses == [HTTP_STATUS_INTERNAL_SERVER_ERROR] * 2
		assert runs == ["coroutine"] * 2

	def test_a_body_by_pieces_that_cerver_answers_leaves_its_key_free (self, client, prefix):
		sent = headers ()
		path = f"/{prefix}/pieces"
		size = PIECES_MAX_SIZE + 1

		# by chunks, its size is only known while it is read
		for _ in range (2):
			assert chunked (client.port, path, b"x" * size, sent) == HTTP_STATUS_PAYLOAD_TOO_LARGE

		assert runs == ["pieces", "pieces"]

class TestTimes:
	def test_a_reservation_that_ends_while_its_handler_runs_does_not_break_the_response (self, client):
		sent = headers ()
		responses = []

		thread = threading.Thread (target=lambda: responses.append (client.post ("/short/slow", json={}, headers=sent)))
		thread.start ()

		assert started.wait (4)
		assert client.post ("/short/slow", json={}, headers=sent).status == HTTP_STATUS_CONFLICT

		# the reservation ended and the first one still runs: it is not "exactly once", the second one runs
		time.sleep (SHORT_RESERVE_SECONDS)
		second = client.post ("/short/slow", json={}, headers=sent)
		thread.join ()

		assert (responses[0].status, second.status) == (HTTP_STATUS_OK, HTTP_STATUS_OK)
		assert runs == ["slow", "slow"]

		# no reservation lived as long as its handler, so no response was kept: the next one runs too
		assert client.post ("/short/slow", json={}, headers=sent).status == HTTP_STATUS_OK
		assert runs == ["slow", "slow", "slow"]

	def test_a_kept_response_ends_with_its_ttl (self, client):
		sent = headers ()

		assert client.post ("/expires/items", json={}, headers=sent).json () == {"run": 1}
		assert client.post ("/expires/items", json={}, headers=sent).json () == {"run": 1}

		time.sleep (SHORT_RESERVE_SECONDS + 0.1)
		assert client.post ("/expires/items", json={}, headers=sent).json () == {"run": 2}

	def test_the_keys_of_redis_end_by_themselves (self, client, redis_server):
		sent = headers ()
		client.post ("/redis/items", json={}, headers=sent)

		# only what the test itself wrote is read, a Redis of tests has few keys
		found = [key for key in redis_server.scan_iter (match="cerver:once:*", count=1000)]
		assert found
		assert all (0 < redis_server.pttl (key) <= 86400 * 1000 for key in found)

class TestAsync:
	def test_an_async_handler_is_rejected_when_it_is_decorated (self):
		once = HttpJson (once=HttpIdempotency (HttpIdempotencyMemoryStore (), scope=scope))

		async def item_create (http_receive, request):
			return None

		for function in (item_create, functools.partial (item_create)):
			with pytest.raises (TypeError):
				once (function)

	def test_a_handler_that_waits_for_its_coroutine_is_not_async (self, client):
		runs.clear ()
		sent = headers ()

		responses = [client.post ("/memory/adapter", json={}, headers=sent) for _ in range (2)]

		assert [response.json () for response in responses] == [{"answered": True}] * 2
		assert runs == ["adapter"]

class TestOptional:
	def test_without_a_key_it_runs_without_protection (self, client):
		for _ in range (2):
			assert client.post ("/optional/items", json={}, headers={USER_HEADER: "ana"}).status == HTTP_STATUS_CREATED

		assert runs == ["create", "create"]

	def test_with_a_key_it_is_protected (self, client):
		sent = headers ()

		for _ in range (2):
			assert client.post ("/optional/items", json={}, headers=sent).status == HTTP_STATUS_CREATED

		assert runs == ["create"]

class TestStoreDown:
	def test_redis_down_is_a_503_and_the_handler_does_not_run (self, client):
		response = client.post ("/down/items", json={}, headers=headers ())

		assert (response.status, response.json ()) == (HTTP_STATUS_SERVICE_UNAVAILABLE, HTTP_IDEMPOTENCY_UNAVAILABLE)
		assert runs == []

	def test_running_without_protection_is_asked_for (self, client):
		sent = headers ()

		for _ in range (2):
			assert client.post ("/unprotected/items", json={}, headers=sent).status == HTTP_STATUS_CREATED

		assert runs == ["create", "create"]

	def test_a_reservation_whose_reply_was_lost_does_not_stay (self, client):
		sent = headers ()

		assert client.post ("/lost/items", json={}, headers=sent).status == HTTP_STATUS_SERVICE_UNAVAILABLE
		assert runs == []

		# nothing ran, so the retry is not told that the first one is still running
		assert client.post ("/lost/items", json={}, headers=sent).status == HTTP_STATUS_CREATED
		assert runs == ["create"]

	def test_a_reservation_that_finds_its_own_value_is_its_own (self, client):
		sent = headers ()

		assert client.post ("/retry/items", json={}, headers=sent).status == HTTP_STATUS_CREATED
		assert client.post ("/retry/items", json={}, headers=sent).status == HTTP_STATUS_CREATED
		assert runs == ["create"]

	def test_a_store_that_fails_once_keeps_the_response_in_its_second_try (self, client):
		sent = headers ()

		first = client.post ("/flaky/items", json={}, headers=sent)
		second = client.post ("/flaky/items", json={}, headers=sent)

		assert first.status == HTTP_STATUS_CREATED
		assert same (first, second)
		assert runs == ["create"]

	def test_a_handler_that_said_that_it_answered_is_kept_also_when_no_byte_left (self):
		store = HttpIdempotencyMemoryStore ()
		once = HttpIdempotency (store, scope=scope)

		reserved = once.reservation ("fingerprint")
		assert store.reserve ("gone", reserved, 60) is None

		# what HttpJson.call () returns for a handler that returned HTTP_JSON_RESPONDED: its client can be gone
		once.finish (("gone", reserved, "fingerprint"), 0, None, None, None)

		assert json.loads (store.reserve ("gone", b"other", 60))["state"] == "done"

	def test_a_response_that_was_kept_and_whose_reply_was_lost_is_kept (self):
		store = HttpIdempotencyMemoryStore ()
		store.reserve ("key", b"reserved", 60)

		assert store.complete ("key", b"reserved", b"done", 60)
		assert store.complete ("key", b"reserved", b"done", 60)
		assert not store.complete ("key", b"reserved", b"other", 60)
		assert store.reserve ("key", b"x", 60) == b"done"

	def test_what_is_kept_is_of_who_reserved_it (self):
		once = HttpIdempotency (HttpIdempotencyMemoryStore (), scope=scope)

		first = once.reservation ("fingerprint")
		second = once.reservation ("fingerprint")

		# two runs of the same request that kept the same response are not taken as one
		assert first != second
		assert once.record ("fingerprint", None, first) != once.record ("fingerprint", None, second)
		assert once.record ("fingerprint", None, first) == once.record ("fingerprint", None, first)

	def test_the_script_of_redis_keeps_it_too (self, redis_server):
		store = HttpIdempotencyRedisStore (redis_server)
		key = f"cerver:once:test-{time.time ()}"

		assert store.reserve (key, b"reserved", 5) is None
		assert store.complete (key, b"reserved", b"done", 5)
		assert store.complete (key, b"reserved", b"done", 5)
		assert not store.complete (key, b"reserved", b"other", 5)
		assert not store.release (key, b"reserved")
		assert store.reserve (key, b"x", 5) == b"done"

	def test_a_store_that_goes_down_after_the_handler_does_not_lose_its_response (self, client):
		sent = headers ()

		assert client.post ("/half/items", json={}, headers=sent).status == HTTP_STATUS_CREATED

		# the reservation is still there: the repeated one does not run while it lives
		assert client.post ("/half/items", json={}, headers=sent).status == HTTP_STATUS_CONFLICT
		assert runs == ["create"]

class TestDeadProcess:
	def request (self, key: str) -> int:
		connection = http.client.HTTPConnection (ADDRESS, ONCE_PORT, timeout=8)
		connection.request ("POST", "/api/die", body=b"{}", headers={"Idempotency-Key": key, USER_HEADER: "ana"})

		try:
			return connection.getresponse ().status

		finally:
			connection.close ()

	def start (self):
		process = start ([sys.executable, "-u", str (ONCE_SCRIPT), str (ONCE_PORT), str (REDIS_PORT), str (ONCE_RESERVE_SECONDS)])
		if (not wait_listening (process, ONCE_PORT)):
			stop (process)
			pytest.fail (f"the service did not listen:\n{output (process)}")

		return process

	def test_a_process_that_dies_in_the_middle_leaves_a_reservation_that_ends_by_itself (self, redis_server):
		key = f"dead-{time.time ()}"

		first = self.start ()
		with pytest.raises ((http.client.HTTPException, ConnectionError)):
			self.request (key)

		assert first.wait (timeout=8) == ONCE_EXIT_CODE

		# another process of the service: the key is still reserved, the retry does not run
		second = self.start ()
		try:
			assert self.request (key) == HTTP_STATUS_CONFLICT
			assert second.poll () is None

			# and when the reservation ends by itself, the retry runs: here, it dies again
			time.sleep (ONCE_RESERVE_SECONDS + 0.2)
			with pytest.raises ((http.client.HTTPException, ConnectionError)):
				self.request (key)

			assert second.wait (timeout=8) == ONCE_EXIT_CODE

		finally:
			stop (second)

@pytest.mark.parametrize ("decorator", [http_signed_request (SIGNATURES), http_signed_url (SIGNATURES)])
def test_a_signature_below_the_key_is_an_error (decorator):
	with pytest.raises (TypeError, match="above"):
		HttpJson (once=HttpIdempotency (HttpIdempotencyMemoryStore (), scope=scope)) (decorator (lambda http_receive, request: {}))

	# without once, any order is good
	HttpJson () (decorator (lambda http_receive, request: {}))
