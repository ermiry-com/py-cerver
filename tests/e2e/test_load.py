"""The time of the requests of an endpoint, and a cerver with more requests than it can handle (cerver 2.3)."""

import asyncio
import pytest
import threading
import time

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import CERVER_HANDLER_TYPE_THREADS
from cerver.http import HTTP_NO_DEADLINE
from cerver.http import HTTP_STATUS_OK
from cerver.http import HttpJson
from cerver.http import HttpLate
from cerver.http import http_async
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_enable_admin_routes
from cerver.http import http_cerver_get
from cerver.http import http_cerver_pool
from cerver.http import http_group
from cerver.http import http_in_time
from cerver.http import http_json
from cerver.http import http_receive_get_time_left
from cerver.http import http_receive_time_left
from cerver.http import http_response_json_send
from cerver.testing import HttpTestClient

pytestmark = [pytest.mark.e2e]

WAIT_SECONDS = 4

ENDPOINT_MILLISECONDS = 5000
GROUP_MILLISECONDS = 9000
SHORT_MILLISECONDS = 200

# more than the short time, with a machine that is busy
BLOCK_SECONDS = 0.8

# also more than the 256 milliseconds that an event loop takes to look at the time
SLOW_SECONDS = 1.5

LONG_SECONDS = 30

LATE_ERROR = {"error": "Service unavailable!"}
SERVER_ERROR = {"error": "Internal error!"}

# what ran, by its name
ran = []

blocked = threading.Event ()
ended = threading.Event ()

# what the after of a slow handler got
afters = []
after_ran = threading.Event ()

def left (http_receive, request):
	return {"left": http_receive_time_left (http_receive), "has": http_receive_get_time_left (http_receive) != HTTP_NO_DEADLINE}

async def left_async (http_receive, request):
	await asyncio.sleep (0)
	return {"left": http_receive_time_left (http_receive)}

def block (http_receive, request):
	blocked.set ()
	time.sleep (BLOCK_SECONDS)
	return {"blocked": True}

def slow (http_receive, request):
	time.sleep (SLOW_SECONDS)
	ran.append ("slow")
	ended.set ()
	return {"left": http_receive_time_left (http_receive)}

def slow_after (request, result, error, seconds):
	afters.append ((result.status, result.data, error, seconds))
	after_ran.set ()

def mark (http_receive, request):
	ran.append ("mark")
	return {"ran": True}

async def sleeper (name: str, seconds: float) -> str:
	try:
		await asyncio.sleep (seconds)

	except asyncio.CancelledError:
		ran.append (f"{name} cancelled")
		raise

	return name

async def late (http_receive, request):
	return {"name": await http_in_time (http_receive, sleeper ("late", LONG_SECONDS))}

async def in_time (http_receive, request):
	return {"name": await http_in_time (http_receive, sleeper ("in time", 0))}

async def own_error (http_receive, request):
	async def fails ():
		raise TimeoutError ("the one of a client")

	return await http_in_time (http_receive, fails ())

async def late_plain (http_receive, request):
	try:
		await http_in_time (http_receive, sleeper ("plain", LONG_SECONDS))

	except HttpLate as error:
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"late": error.result.status})

def create_service (handler_type: int, port: int) -> int:
	service = http_cerver_configuration ("load", port=port, n_threads=1, handler_type=handler_type)
	http_cerver = http_cerver_get (service)
	http_cerver_enable_admin_routes (http_cerver, True)

	http_cerver_pool (http_cerver, "limited", 1, queue_timeout=SHORT_MILLISECONDS, max_parked=8)

	api = http_group (http_cerver, "api")
	api.get ("/none") (http_json (left))
	api.get ("/left", timeout=ENDPOINT_MILLISECONDS) (http_json (left))
	api.get ("/left/async", timeout=ENDPOINT_MILLISECONDS) (http_json (left_async))
	api.get ("/late", timeout=SHORT_MILLISECONDS) (http_json (late))
	api.get ("/late/plain", timeout=SHORT_MILLISECONDS) (late_plain)
	api.get ("/intime", timeout=ENDPOINT_MILLISECONDS) (http_json (in_time))
	api.get ("/intime/none") (http_json (in_time))
	api.get ("/own", timeout=ENDPOINT_MILLISECONDS) (http_json (own_error))
	api.get ("/own/none") (http_json (own_error))
	api.get ("/block") (http_json (block))
	api.get ("/mark", timeout=SHORT_MILLISECONDS) (http_json (mark))
	api.get ("/limited/block", pool="limited") (http_json (block))
	api.get ("/limited/mark", pool="limited") (http_json (mark))

	api.get ("/slow", timeout=SHORT_MILLISECONDS) (http_json (slow))
	api.get ("/slow/answer", timeout=SHORT_MILLISECONDS, timeout_answer=True) (http_json (slow))
	api.get ("/slow/after", timeout=SHORT_MILLISECONDS, timeout_answer=True) (HttpJson (after=slow_after) (slow))
	api.get ("/left/answer", timeout=ENDPOINT_MILLISECONDS, timeout_answer=True) (http_json (left))

	answered = api.subgroup ("answered")
	answered.timeout (SHORT_MILLISECONDS, answer=True)
	answered.get ("/inherits") (http_json (slow))
	answered.get ("/own", timeout_answer=False) (http_json (slow))

	timed = api.subgroup ("timed")
	timed.timeout (GROUP_MILLISECONDS)
	timed.get ("/inherits") (http_json (left))
	timed.get ("/own", timeout=ENDPOINT_MILLISECONDS) (http_json (left))
	timed.get ("/none", timeout=0) (http_json (left))

	return service

@pytest.fixture (scope="module", params=[CERVER_HANDLER_TYPE_EVENTS, CERVER_HANDLER_TYPE_THREADS], ids=["events", "threads"])
def client (request):
	# another test of this process could stop the loop, that answers 503 until it is started again
	http_async.start ()

	with HttpTestClient (lambda port: create_service (request.param, port)) as test_client:
		test_client.handler_type = request.param
		yield test_client

@pytest.fixture (autouse=True)
def records ():
	ran.clear ()
	blocked.clear ()
	ended.clear ()
	afters.clear ()
	after_ran.clear ()

def events_only (client) -> None:
	if (client.handler_type != CERVER_HANDLER_TYPE_EVENTS):
		pytest.skip ("only the event loops have a queue of requests")

def while_blocked (client, path: str, function) -> tuple:
	"""Runs a function while a request has the only thread of a pool.

	Returns:
		What the function returned, and the status of the request that had the thread.
	"""
	statuses = []
	thread = threading.Thread (target=lambda: statuses.append (client.get (path).status))
	thread.start ()

	assert blocked.wait (WAIT_SECONDS)

	try:
		result = function ()

	finally:
		thread.join ()

	return result, statuses[0]

class TestTimeLeft:

	def test_a_request_without_a_time_has_none (self, client):
		assert client.get ("/api/none").json () == {"left": None, "has": False}

	@pytest.mark.parametrize ("path, milliseconds", (
		("/api/left", ENDPOINT_MILLISECONDS), ("/api/left/async", ENDPOINT_MILLISECONDS),
		("/api/timed/inherits", GROUP_MILLISECONDS), ("/api/timed/own", ENDPOINT_MILLISECONDS)
	))
	def test_a_handler_knows_what_it_has_left (self, client, path, milliseconds):
		seconds = client.get (path).json ()["left"]

		assert (milliseconds / 1000 - WAIT_SECONDS) < seconds <= milliseconds / 1000

	def test_an_endpoint_takes_out_the_time_of_its_group (self, client):
		assert client.get ("/api/timed/none").json ()["left"] is None

class TestInTime:

	def test_what_an_async_handler_awaits_ends_with_the_time_of_its_request (self, client):
		start = time.monotonic ()
		response = client.get ("/api/late")

		assert (response.status, response.json ()) == (503, LATE_ERROR)
		assert response.headers["retry-after"] == "1"
		assert SHORT_MILLISECONDS / 1000 * 0.9 < time.monotonic () - start < WAIT_SECONDS
		assert ran == ["late cancelled"]

	def test_a_handler_that_sends_its_response_answers_it (self, client):
		assert client.get ("/api/late/plain").json () == {"late": 503}

	@pytest.mark.parametrize ("path", ("/api/intime", "/api/intime/none"))
	def test_what_ends_in_time_is_returned (self, client, path):
		assert client.get (path).json () == {"name": "in time"}

	@pytest.mark.parametrize ("path", ("/api/own", "/api/own/none"))
	def test_the_timeout_of_what_was_awaited_is_not_the_one_of_the_request (self, client, path):
		response = client.get (path)

		assert (response.status, response.json ()) == (500, SERVER_ERROR)

class TestTimeoutAnswer:

	@pytest.mark.parametrize ("path", ("/api/slow/answer", "/api/answered/inherits"))
	def test_the_client_of_a_slow_handler_is_answered (self, client, path):
		events_only (client)

		start = time.monotonic ()
		response = client.get (path)
		seconds = time.monotonic () - start

		assert response.status == 503
		assert SHORT_MILLISECONDS / 1000 * 0.9 < seconds < SLOW_SECONDS

		# the handler was not interrupted, and what it sends is not the answer of the next request
		assert ended.wait (WAIT_SECONDS)
		assert ran == ["slow"]
		assert client.get ("/api/mark").json () == {"ran": True}

	def test_the_after_of_a_late_handler_gets_a_result_that_its_client_did_not (self, client):
		events_only (client)

		assert client.get ("/api/slow/after").status == 503
		assert after_ran.wait (WAIT_SECONDS)

		(status, data, error, seconds), = afters
		assert (status, data, error) == (HTTP_STATUS_OK, {"left": 0}, None)
		assert seconds > SHORT_MILLISECONDS / 1000

	@pytest.mark.parametrize ("path", ("/api/slow", "/api/answered/own"))
	def test_without_it_a_slow_handler_answers_late (self, client, path):
		response = client.get (path)

		assert (response.status, response.json ()) == (200, {"left": 0})

	def test_a_handler_that_ends_in_time_answers (self, client):
		assert client.get ("/api/left/answer").json ()["has"]

	def test_with_a_thread_for_each_connection_it_answers_late (self, client):
		if (client.handler_type != CERVER_HANDLER_TYPE_THREADS):
			pytest.skip ("only the event loops answer it")

		assert client.get ("/api/slow/answer").status == 200

class TestQueue:

	@pytest.mark.parametrize ("path, waits", (("/api/block", "/api/mark"), ("/api/limited/block", "/api/limited/mark")))
	def test_a_request_that_waited_too_long_does_not_run (self, client, path, waits):
		events_only (client)

		response, status = while_blocked (client, path, lambda: client.get (waits))

		assert status == 200
		assert response.status == 503
		assert "retry-after" in response.headers
		assert ran == []

		# with a free thread it runs
		assert client.get (waits).status == 200
		assert ran == ["mark"]

	def test_the_metrics_are_answered_when_the_threads_are_busy (self, client):
		events_only (client)

		def metrics ():
			start = time.monotonic ()
			return client.get ("/api/cerver/metrics"), time.monotonic () - start

		(response, seconds), status = while_blocked (client, "/api/block", metrics)

		assert (response.status, status) == (200, 200)
		assert seconds < BLOCK_SECONDS / 2
		assert b"cerver_http_pool_expired_total" in response.body
