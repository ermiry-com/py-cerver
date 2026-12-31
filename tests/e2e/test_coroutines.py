"""The async handlers: their coroutines run in one loop, and each request is answered and completed once."""

import asyncio
import contextvars
import ctypes
import functools
import http.client
import pytest
import socket
import struct
import threading
import time

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import CERVER_HANDLER_TYPE_THREADS
from cerver.http import HTTP_DEFERRED_ABANDON_CLIENT
from cerver.http import HTTP_DEFERRED_ABANDON_STOP
from cerver.http import HTTP_DEFERRED_ABANDON_TIMEOUT
from cerver.http import HTTP_MIDDLEWARE_RESULT_CONTINUE
from cerver.http import HTTP_ROUTE_MODIFIER_WEB_SOCKET
from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HTTP_STATUS_INTERNAL_SERVER_ERROR
from cerver.http import HTTP_STATUS_NOT_FOUND
from cerver.http import HttpAsyncAbandoned
from cerver.http import HttpAsyncEnded
from cerver.http import HttpError
from cerver.http import HttpJson
from cerver.http import HttpResult
from cerver.http import coroutines
from cerver.http import http_after
from cerver.http import http_async
from cerver.http import http_async_stop
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_deferred_timeout
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_receive_get_stage
from cerver.http import http_receive_is_client_gone
from cerver.http import http_request_get_param_value
from cerver.http import http_response_json_send
from cerver.http import http_request_set_dirname
from cerver.http import http_response_handle_video_generate
from cerver.http import http_response_send_file_generate
from cerver.testing import HttpTestClient

pytestmark = [pytest.mark.e2e]

SERVER_ERROR = {"error": "Internal error!"}
BUSY_ERROR = {"error": "Service unavailable!"}

SECRET = "the secret of the exception"

WAIT_SECONDS = 4
SLOW_SECONDS = 0.3
LONG_SECONDS = 30
BLOCK_SECONDS = 0.3
BLOCK_LONG_SECONDS = 1
STUBBORN_SECONDS = 1
CANCEL_SECONDS = 0.2
TEARDOWN_SECONDS = 3
SETTLE_SECONDS = 0.05
DEFERRED_TIMEOUT = 1500

LARGE_BODY_SIZE = 1 << 25
CONCURRENT_REQUESTS = 50

LOOP_THREAD = "cerver-async"
POOL_THREAD = "cerver-async-pool"
WATCH_THREAD = "cerver-async-watch"

FILE_PATH = b"/home/pycerver/LICENSE"

STARTUP_SECONDS = 1

# SO_LINGER with no time: the close sends a RST
LINGER_RESET = struct.pack ("ii", 1, 0)

completed = []
errors = []
afters = []
works = []
threads = []
middlewares = []
ended = []
registered = []
wrapped_errors = []
traces = []

trace = contextvars.ContextVar ("trace", default=None)

after_ran = threading.Event ()
work_ran = threading.Event ()
started = threading.Event ()
cancelled = threading.Event ()
ignored = threading.Event ()
child_ended = threading.Event ()

receive_complete = coroutines.http_receive_complete

def complete_record (http_receive):
	completed.append (http_receive)
	return receive_complete (http_receive)

def after_record (request, result, error, seconds):
	afters.append ((result, error, seconds, threading.current_thread ().name))
	traces.append (trace.get ())
	after_ran.set ()

def work_record (*arguments, **named):
	works.append ((arguments, named, threading.current_thread ().name))
	work_ran.set ()

recorded = HttpJson (on_error=lambda request, error: errors.append (error), after=after_record)

def kept (function):
	@functools.wraps (function)
	def handler (http_receive, request):
		return function (http_receive, request)

	return handler

def hidden (function):
	"""A decorator that does not say what it decorates: nobody knows that it is async until it returns its coroutine."""
	def handler (http_receive, request):
		return function (http_receive, request)

	return handler

async def data (http_receive, request):
	threads.append (threading.current_thread ().name)
	await asyncio.sleep (0)
	return {"name": "ñandú"}

async def created (http_receive, request):
	await asyncio.sleep (0)
	return HttpResult ({"id": 1}, HTTP_STATUS_CREATED, {"Location": "/api/1"})

async def not_found (http_receive, request):
	await asyncio.sleep (0)
	raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

async def exception (http_receive, request):
	await asyncio.sleep (0)
	raise RuntimeError (SECRET)

async def nan (http_receive, request):
	return float ("nan")

async def param (http_receive, request):
	await asyncio.sleep (0)
	return {"id": http_request_get_param_value (request, "id"), "gone": http_receive_is_client_gone (http_receive)}

async def slow (http_receive, request):
	await asyncio.sleep (SLOW_SECONDS)
	return {"slow": True}

async def waits (http_receive, request):
	started.set ()

	try:
		await asyncio.sleep (LONG_SECONDS)

	except asyncio.CancelledError:
		cancelled.set ()
		raise

	return {"never": True}

async def ignores (http_receive, request):
	started.set ()

	try:
		await asyncio.sleep (LONG_SECONDS)

	except asyncio.CancelledError:
		ignored.set ()

	await asyncio.sleep (SLOW_SECONDS)
	return {"late": True}

async def stubborn (http_receive, request):
	started.set ()

	try:
		await asyncio.sleep (LONG_SECONDS)

	except asyncio.CancelledError:
		ignored.set ()

	# longer than what a stop waits for a cancelled coroutine
	await asyncio.sleep (STUBBORN_SECONDS)
	return {"late": True}

async def child (http_receive):
	await asyncio.sleep (SLOW_SECONDS)

	try:
		http_receive_get_stage (http_receive)

	# ctypes wraps what the pointer raised
	except ctypes.ArgumentError as error:
		ended.append (str (error))

	child_ended.set ()

async def parent (http_receive, request):
	asyncio.get_running_loop ().create_task (child (http_receive))
	return {"parent": True}

async def blocks (http_receive, request):
	time.sleep (BLOCK_SECONDS)
	return {"blocked": True}

async def blocks_long (http_receive, request):
	time.sleep (BLOCK_LONG_SECONDS)
	return {"blocked": True}

async def traced (http_receive, request):
	await asyncio.sleep (0)
	trace.set ("of the coroutine")
	return {"traced": True}

async def stops (http_receive, request):
	return {"remaining": http_async_stop (0)}

async def large (http_receive, request):
	return "x" * LARGE_BODY_SIZE

async def works_after (http_receive, request):
	await asyncio.sleep (0)
	return {"taken": http_after (http_receive, work_record, "one", name="two")}

async def works_many (http_receive, request):
	return {"taken": [http_after (http_receive, work_record, index) for index in range (9)]}

def works_plain (http_receive, request):
	return {"taken": http_after (http_receive, work_record, "plain")}

def works_fail (http_receive, request):
	return {"taken": http_after (http_receive, exception_work)}

def exception_work ():
	work_ran.set ()
	raise RuntimeError (SECRET)

async def sends (http_receive, request):
	await asyncio.sleep (0)
	http_response_json_send (http_receive, HTTP_STATUS_CREATED, {"plain": True})

# the three functions of cerver with a format, that get their pointers without the types of the other ones
async def sends_file (http_receive, request):
	await asyncio.sleep (0)
	http_request_set_dirname (request, "async")
	http_response_send_file_generate (http_receive, 200, FILE_PATH)

async def sends_video (http_receive, request):
	await asyncio.sleep (0)
	http_response_handle_video_generate (http_receive, FILE_PATH)

async def startup_slow ():
	await asyncio.sleep (STARTUP_SECONDS)

async def sends_nothing (http_receive, request):
	await asyncio.sleep (0)

async def sends_error (http_receive, request):
	await asyncio.sleep (0)
	raise RuntimeError (SECRET)

async def prefixed (prefix, http_receive, request):
	await asyncio.sleep (0)
	return {"prefix": prefix}

class DataHandler:

	async def __call__ (self, http_receive, request):
		await asyncio.sleep (0)
		return {"object": True}

def raises_before (http_receive, request):
	"""Its coroutine is never created."""
	raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

HANDLERS = {
	"partial": functools.partial (prefixed, "one"), "object": DataHandler (), "hidden": hidden (data),
	"hidden-object": hidden (DataHandler ()), "hidden-exception": hidden (exception), "hidden-raises": hidden (raises_before),
	"data": data, "created": created, "not-found": not_found, "exception": exception, "nan": nan,
	"slow": slow, "waits": waits, "ignores": ignores, "parent": parent, "blocks": blocks, "large": large,
	"works": works_after, "works-many": works_many, "works-plain": works_plain, "works-fail": works_fail,
	"blocks-long": blocks_long, "traced": traced, "stops": stops, "stubborn": stubborn,
	"kept": kept (data), "returned": lambda http_receive, request: data (http_receive, request)
}

def before (http_receive, request):
	middlewares.append (("before", threading.current_thread ().name))
	return HTTP_MIDDLEWARE_RESULT_CONTINUE

def after (http_receive, request):
	middlewares.append (("after", threading.current_thread ().name))

# what decides for a request can not be async: the package refuses it, it does not take its coroutine as a yes
async def before_async (http_receive, request):
	return HTTP_MIDDLEWARE_RESULT_CONTINUE

def create_service (handler_type: int, port: int) -> int:
	service = http_cerver_configuration ("coroutines", port=port, n_threads=4, handler_type=handler_type)
	http_cerver = http_cerver_get (service)

	http_cerver_set_deferred_timeout (http_cerver, DEFERRED_TIMEOUT if (handler_type == CERVER_HANDLER_TYPE_EVENTS) else 0)

	for prefix, decorator in (("json", http_json), ("recorded", recorded)):
		group = http_group (http_cerver, prefix)
		for name, handler in HANDLERS.items ():
			group.get (f"/{name}") (decorator (handler))

		group.get ("/items/:id") (decorator (param))

	plain = http_group (http_cerver, "plain")
	plain.get ("/sends") (sends)
	plain.post ("/sends") (sends)
	plain.put ("/sends") (sends)
	plain.patch ("/sends") (sends)
	plain.delete ("/sends") (sends)
	plain.get ("/kept") (kept (sends))
	plain.get ("/nothing") (sends_nothing)
	plain.get ("/file") (sends_file)
	plain.get ("/video") (sends_video)
	plain.get ("/error") (sends_error)

	wrapped = http_group (http_cerver, "wrapped")
	wrapped.before (before)
	wrapped.after (after)
	wrapped.get ("/data") (http_json (data))

	guarded = http_group (http_cerver, "guarded")
	guarded.before (before_async)
	guarded.get ("/data") (http_json (data))

	for settings in ({"modifier": HTTP_ROUTE_MODIFIER_WEB_SOCKET}, {"body_streaming": True}):
		try:
			plain.get ("/refused", **settings) (sends)

		except TypeError as error:
			registered.append (error)

	try:
		plain.post ("/refused-json", body_streaming=True) (http_json (data))

	except TypeError as error:
		registered.append (error)

	# a normal function that keeps the name of an async one is not refused: it can await it by its own means
	try:
		plain.post ("/kept-stream", body_streaming=True) (kept (sends))

	except TypeError as error:
		wrapped_errors.append (error)

	return service

@pytest.fixture (scope="module", params=[CERVER_HANDLER_TYPE_EVENTS, CERVER_HANDLER_TYPE_THREADS], ids=["events", "threads"])
def client (request):
	registered.clear ()
	wrapped_errors.clear ()
	coroutines.http_receive_complete = complete_record

	# the last module, or the last handler type, stopped it
	http_async.start ()

	with HttpTestClient (functools.partial (create_service, request.param)) as test_client:
		test_client.handler_type = request.param
		yield test_client

	assert http_async_stop (WAIT_SECONDS) == 0

	coroutines.http_receive_complete = receive_complete

@pytest.fixture (autouse=True)
def records ():
	# a request is completed after its client has its response: the ones of the last test end first
	http_async.wait (WAIT_SECONDS)
	time.sleep (SETTLE_SECONDS)

	for record in (completed, errors, afters, works, threads, middlewares, ended, traces):
		record.clear ()

	for event in (after_ran, work_ran, started, cancelled, ignored, child_ended):
		event.clear ()

def loop_threads () -> int:
	return sum (1 for thread in threading.enumerate () if (thread.name == LOOP_THREAD))

def events_only (client):
	if (client.handler_type != CERVER_HANDLER_TYPE_EVENTS):
		pytest.skip ("the notice of a request that nobody waits for needs the event loops")

def completed_wait (count: int) -> None:
	limit = time.monotonic () + WAIT_SECONDS
	while ((len (completed) < count) and (time.monotonic () < limit)):
		time.sleep (0.01)

	# a second one would come right after
	time.sleep (0.05)
	assert len (completed) == count

def recorded_after () -> tuple:
	assert after_ran.wait (WAIT_SECONDS)
	assert len (afters) == 1

	return afters[0]

def send (client, path: str) -> socket.socket:
	connection = socket.create_connection (("127.0.0.1", client.port), timeout=WAIT_SECONDS)
	connection.sendall (f"GET {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode ("utf-8"))
	return connection

def status_get (client, path: str, statuses: list) -> None:
	connection = http.client.HTTPConnection ("127.0.0.1", client.port, timeout=WAIT_SECONDS * 2)

	try:
		connection.request ("GET", path, headers={"Connection": "close"})
		response = connection.getresponse ()
		response.read ()
		statuses.append (response.status)

	except OSError as error:
		statuses.append (error)

	finally:
		connection.close ()

def together (client, path: str, count: int) -> list:
	statuses = []
	requests = [threading.Thread (target=status_get, args=(client, path, statuses)) for _ in range (count)]

	for request in requests:
		request.start ()

	for request in requests:
		request.join ()

	return statuses

class TestAnswers:

	@pytest.mark.parametrize ("name, status, body", [
		("data", 200, {"name": "ñandú"}), ("created", 201, {"id": 1}), ("not-found", 404, {"error": "Not found!"}),
		("exception", 500, SERVER_ERROR), ("nan", 500, SERVER_ERROR), ("kept", 200, {"name": "ñandú"}),
		("returned", 200, {"name": "ñandú"}), ("partial", 200, {"prefix": "one"}), ("object", 200, {"object": True}),
		("hidden", 200, {"name": "ñandú"}), ("hidden-object", 200, {"object": True}), ("hidden-exception", 500, SERVER_ERROR)
	])
	def test_a_coroutine_is_answered_and_completed_once (self, client, name, status, body):
		response = client.get (f"/json/{name}")

		assert response.status == status
		assert response.json () == body

		completed_wait (1)

	@pytest.mark.parametrize ("name", ("partial", "object", "hidden", "hidden-object"))
	def test_what_does_not_look_async_runs_in_the_loop_and_after_gets_its_result (self, client, name):
		assert client.get (f"/recorded/{name}").status == 200

		result, error, seconds, thread = recorded_after ()

		assert thread.startswith (POOL_THREAD)
		assert error is None
		assert result.status == 200

	def test_an_exception_before_the_coroutine_is_answered_in_the_thread_of_the_request (self, client):
		response = client.get ("/recorded/hidden-raises")

		assert (response.status, response.json ()) == (404, {"error": "Not found!"})

		result, error, seconds, thread = recorded_after ()

		assert not thread.startswith (POOL_THREAD)
		assert result.status == 404

	def test_the_headers_of_a_result_are_sent (self, client):
		response = client.get ("/json/created")

		assert response.headers["Location"] == "/api/1"

	def test_the_text_of_an_exception_is_only_for_on_error (self, client):
		response = client.get ("/recorded/exception")

		assert SECRET not in response.text ()
		assert [str (error) for error in errors] == [SECRET]

		result, error, seconds, thread = recorded_after ()
		assert result.status == 500
		assert str (error) == SECRET

	def test_the_request_is_used_inside_of_the_coroutine (self, client):
		response = client.get ("/json/items/42")

		assert response.json () == {"id": "42", "gone": False}

	def test_the_coroutine_runs_in_the_loop_and_the_rest_in_the_pool (self, client):
		assert client.get ("/recorded/data").status == 200

		result, error, seconds, thread = recorded_after ()

		assert threads == [LOOP_THREAD]
		assert thread.startswith (POOL_THREAD)
		assert error is None
		assert result.data == {"name": "ñandú"}

	def test_the_middlewares_run_around_a_coroutine (self, client):
		assert client.get ("/wrapped/data").json () == {"name": "ñandú"}

		completed_wait (1)
		assert [name for name, thread in middlewares] == ["before", "after"]

	# the package refuses the coroutine of the middleware without running it
	@pytest.mark.filterwarnings ("ignore:coroutine .before_async. was never awaited:RuntimeWarning")
	def test_an_async_middleware_that_decides_lets_nothing_in (self, client):
		response = client.get ("/guarded/data")

		# cerver answers for a middleware that stops its request without a response: a route that is missing is a 404
		assert response.status == HTTP_STATUS_INTERNAL_SERVER_ERROR
		assert threads == []

		completed_wait (0)

class TestPlain:

	@pytest.mark.parametrize ("method", ["get", "post", "put", "patch", "delete"])
	def test_an_async_handler_sends_its_own_response (self, client, method):
		response = getattr (client, method) ("/plain/sends")

		assert response.status == 201
		assert response.json () == {"plain": True}

		completed_wait (1)

	def test_a_decorator_can_hide_the_coroutine (self, client):
		assert client.get ("/plain/kept").status == 201

		completed_wait (1)

	@pytest.mark.parametrize ("name", ["nothing", "error"])
	def test_cerver_answers_the_one_that_sent_nothing (self, client, name):
		assert client.get (f"/plain/{name}").status == 500

		completed_wait (1)

	def test_a_request_that_can_not_be_deferred_is_refused_when_it_is_registered (self, client):
		assert len (registered) == 3
		assert wrapped_errors == []

	@pytest.mark.parametrize ("name", ["file", "video"])
	def test_an_async_handler_sends_a_file (self, client, name):
		response = client.get (f"/plain/{name}")

		assert response.status == 200
		with open (FILE_PATH, "rb") as file:
			assert len (response.body) == len (file.read ())

		completed_wait (1)

class TestLoop:

	def test_the_requests_wait_at_the_same_time (self, client):
		events_only (client)

		start = time.monotonic ()

		statuses = together (client, "/json/slow", CONCURRENT_REQUESTS)

		assert statuses == [200] * CONCURRENT_REQUESTS
		assert (time.monotonic () - start) < (SLOW_SECONDS * 4)

		completed_wait (CONCURRENT_REQUESTS)

	def test_the_request_after_the_limit_is_answered_with_503 (self, client):
		events_only (client)

		assert http_async.wait (WAIT_SECONDS)

		http_async.configure (max_requests=2)

		try:
			statuses = together (client, "/json/slow", 6)

		finally:
			http_async.configure (max_requests=coroutines.HTTP_ASYNC_DEFAULT_MAX_REQUESTS)

		assert sorted (statuses) == [200, 200, 503, 503, 503, 503]

		completed_wait (2)

	def test_a_call_that_blocks_is_noticed (self, client):
		stalls = http_async.n_stalls

		assert client.get ("/json/blocks").status == 200

		limit = time.monotonic () + WAIT_SECONDS
		while ((http_async.n_stalls == stalls) and (time.monotonic () < limit)):
			time.sleep (0.01)

		assert http_async.n_stalls > stalls

	def test_what_runs_after_a_coroutine_sees_its_context_and_the_next_request_does_not (self, client):
		assert client.get ("/recorded/traced").status == 200
		assert after_ran.wait (WAIT_SECONDS)
		assert traces == ["of the coroutine"]

		for _ in range (coroutines.HTTP_ASYNC_DEFAULT_THREADS * 2):
			assert client.get ("/recorded/data").status == 200

		assert http_async.wait (WAIT_SECONDS)
		time.sleep (SETTLE_SECONDS)
		assert traces[1:] == [None] * (coroutines.HTTP_ASYNC_DEFAULT_THREADS * 2)

	def test_the_loop_is_not_stopped_from_a_coroutine (self, client):
		assert client.get ("/json/stops").status == 500
		assert client.get ("/json/data").status == 200

	def test_a_task_that_outlives_its_request_can_not_use_it (self, client):
		assert client.get ("/json/parent").status == 200

		assert child_ended.wait (WAIT_SECONDS)
		assert len (ended) == 1
		assert HttpAsyncEnded.__name__ in ended[0]

	def test_a_client_that_does_not_read_stops_nobody (self, client):
		events_only (client)

		connection = send (client, "/json/large")

		try:
			start = time.monotonic ()

			statuses = together (client, "/json/slow", CONCURRENT_REQUESTS)

			assert statuses == [200] * CONCURRENT_REQUESTS
			assert (time.monotonic () - start) < (SLOW_SECONDS * 4)

		finally:
			connection.setsockopt (socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)
			connection.close ()

		completed_wait (CONCURRENT_REQUESTS + 1)

class TestAbandoned:

	def test_a_request_without_time_is_cancelled (self, client):
		events_only (client)

		response = client.get ("/recorded/waits")

		assert response.status == 503
		assert cancelled.wait (WAIT_SECONDS)

		result, error, seconds, thread = recorded_after ()
		assert result is None
		assert isinstance (error, HttpAsyncAbandoned)
		assert error.reason == HTTP_DEFERRED_ABANDON_TIMEOUT
		assert len (errors) == 1

		completed_wait (1)

	def test_a_client_that_left_cancels_its_coroutine (self, client):
		events_only (client)

		connection = send (client, "/recorded/waits")
		assert started.wait (WAIT_SECONDS)

		connection.setsockopt (socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)
		connection.close ()

		assert cancelled.wait (WAIT_SECONDS)

		result, error, seconds, thread = recorded_after ()
		assert isinstance (error, HttpAsyncAbandoned)
		assert error.reason in (HTTP_DEFERRED_ABANDON_CLIENT, HTTP_DEFERRED_ABANDON_TIMEOUT)

		completed_wait (1)

	def test_a_client_that_left_before_its_coroutine_started_is_completed (self, client):
		events_only (client)

		blocked = threading.Thread (target=status_get, args=(client, "/json/blocks-long", []))
		blocked.start ()
		time.sleep (BLOCK_SECONDS)

		# its task waits behind the one that blocks the loop
		connection = send (client, "/recorded/waits")
		time.sleep (SETTLE_SECONDS)
		connection.setsockopt (socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)
		connection.close ()

		blocked.join ()

		result, error, seconds, thread = recorded_after ()
		assert isinstance (error, HttpAsyncAbandoned)
		assert not started.is_set ()

		completed_wait (2)
		assert http_async.wait (WAIT_SECONDS)

	def test_a_coroutine_that_ignores_its_cancellation_is_completed_when_it_ends (self, client):
		events_only (client)

		assert client.get ("/recorded/ignores").status == 503
		assert ignored.wait (WAIT_SECONDS)

		assert completed == []

		result, error, seconds, thread = recorded_after ()
		assert isinstance (error, HttpAsyncAbandoned)

		completed_wait (1)

class TestWorks:

	def test_a_work_runs_after_the_response_of_a_coroutine (self, client):
		assert client.get ("/json/works").json () == {"taken": True}

		assert work_ran.wait (WAIT_SECONDS)
		assert [(arguments, named) for arguments, named, thread in works] == [(("one", ), {"name": "two"})]
		assert not works[0][2].startswith (LOOP_THREAD)

	def test_a_request_has_eight_works (self, client):
		assert client.get ("/json/works-many").json () == {"taken": ([True] * 8) + [False]}

		limit = time.monotonic () + WAIT_SECONDS
		while ((len (works) < 8) and (time.monotonic () < limit)):
			time.sleep (0.01)

		assert [arguments for arguments, named, thread in works] == [(index, ) for index in range (8)]

	def test_a_work_runs_after_a_handler_that_is_not_async (self, client):
		assert client.get ("/json/works-plain").json () == {"taken": True}

		assert work_ran.wait (WAIT_SECONDS)
		assert works[0][0] == ("plain", )

	def test_the_exception_of_a_work_stops_nothing (self, client):
		assert client.get ("/json/works-fail").json () == {"taken": True}
		assert work_ran.wait (WAIT_SECONDS)

		assert client.get ("/json/data").status == 200

class TestStop:

	def test_a_stop_answers_what_waits_and_the_loop_is_closed_until_it_starts_again (self, client):
		events_only (client)

		hooks = []
		http_async.on_shutdown (lambda: hooks.append ("shutdown"))
		http_async.on_startup (lambda: hooks.append ("startup"))

		try:
			connection = send (client, "/recorded/waits")
			assert started.wait (WAIT_SECONDS)

			assert http_async_stop (0.05) == 0

			assert cancelled.is_set ()
			assert hooks == ["shutdown"]

			result, error, seconds, thread = recorded_after ()
			assert result.status == 503
			assert error is None

			assert b" 503 " in connection.recv (1 << 12).split (b"\r\n")[0]
			connection.close ()

			completed_wait (1)

			# the requests that come while the cerver drains do not start another loop
			assert http_async_stop (0) == 0
			assert client.get ("/json/data").status == 503
			assert hooks == ["shutdown"]

			http_async.start ()

			assert client.get ("/json/data").status == 200
			assert hooks == ["shutdown", "startup"]

		finally:
			http_async.startup.clear ()
			http_async.shutdown.clear ()
			http_async.start ()

	def test_a_coroutine_that_does_not_end_in_time_is_completed_by_the_stop (self, client, monkeypatch):
		events_only (client)

		monkeypatch.setattr (coroutines, "HTTP_ASYNC_CANCEL_SECONDS", CANCEL_SECONDS)

		# a cerver of its own, to see how long its teardown takes
		with HttpTestClient (functools.partial (create_service, CERVER_HANDLER_TYPE_EVENTS)) as own:
			try:
				connection = send (own, "/recorded/stubborn")
				assert started.wait (WAIT_SECONDS)

				assert http_async_stop (0.05) == 1
				assert ignored.is_set ()

				assert b" 503 " in connection.recv (1 << 12).split (b"\r\n")[0]
				connection.close ()

				result, error, seconds, thread = recorded_after ()
				assert result.status == 503

				assert http_async.count () == 0
				completed_wait (1)

				# its coroutine never runs again: nothing else happens when its time passes
				time.sleep (STUBBORN_SECONDS + CANCEL_SECONDS)
				assert len (completed) == 1
				assert len (afters) == 1

				teardown = time.monotonic ()

			finally:
				http_async.start ()

		assert (time.monotonic () - teardown) < TEARDOWN_SECONDS

class TestPool:

	def test_a_pool_that_can_not_start_a_thread_completes_its_request_once (self, client, monkeypatch):
		# a pool without threads, so its first work has to start one
		assert http_async_stop (WAIT_SECONDS) == 0
		http_async.start ()

		thread_start = threading.Thread.start
		failed = []

		def start_fails_once (thread):
			if (thread.name.startswith (POOL_THREAD) and (not failed)):
				failed.append (thread.name)
				raise RuntimeError ("can't start new thread")

			thread_start (thread)

		monkeypatch.setattr (threading.Thread, "start", start_fails_once)

		# the pool keeps the work that it could not give to a thread, and the next request starts the thread that takes it
		assert client.get ("/json/data").status == 200
		assert client.get ("/json/data").status == 200

		assert len (failed) == 1
		assert http_async.wait (WAIT_SECONDS)

		completed_wait (2)

	def test_the_stop_after_one_that_completed_a_queued_request_does_not_wait (self, client, monkeypatch):
		events_only (client)

		assert http_async_stop (WAIT_SECONDS) == 0

		monkeypatch.setattr (coroutines, "HTTP_ASYNC_CANCEL_SECONDS", CANCEL_SECONDS)
		http_async.configure (n_threads=1)
		http_async.reopen ()

		blocked, queued = None, None

		try:
			# its response waits for a client that does not read, in the only thread of the pool
			blocked = send (client, "/json/large")
			time.sleep (SLOW_SECONDS)

			# so the end of this one waits in the queue of the pool, and the stop completes it
			queued = send (client, "/json/data")
			time.sleep (SLOW_SECONDS)

			http_async_stop (0.05)

		finally:
			for connection in (blocked, queued):
				if (connection is not None):
					connection.setsockopt (socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)
					connection.close ()

			http_async.configure (n_threads=coroutines.HTTP_ASYNC_DEFAULT_THREADS)

		assert http_async.wait (WAIT_SECONDS)

		http_async.start ()

		start = time.monotonic ()

		assert http_async_stop (WAIT_SECONDS) == 0
		assert (time.monotonic () - start) < 0.5

		http_async.start ()

	def test_the_shutdown_runs_after_a_startup_that_ended_while_the_stop_waited (self, client):
		assert http_async_stop (WAIT_SECONDS) == 0

		hooks = []
		http_async.on_startup (startup_slow)
		http_async.on_shutdown (lambda: hooks.append ("shutdown"))

		try:
			http_async.reopen ()

			statuses = []
			waiting = threading.Thread (target=status_get, args=(client, "/json/data", statuses))
			waiting.start ()
			time.sleep (CANCEL_SECONDS)

			start = time.monotonic ()

			# the startup ends by itself before these seconds
			http_async_stop (STARTUP_SECONDS * 3)

			assert hooks == ["shutdown"]
			assert (time.monotonic () - start) < (STARTUP_SECONDS + 1)

			waiting.join ()
			assert statuses == [503]

		finally:
			http_async.startup.clear ()
			http_async.shutdown.clear ()
			http_async.start ()

	def test_the_loop_works_without_the_thread_that_watches_it (self, client, monkeypatch):
		assert http_async_stop (WAIT_SECONDS) == 0
		http_async.reopen ()

		thread_start = threading.Thread.start

		def start_without_watch (thread):
			if (thread.name == WATCH_THREAD):
				raise RuntimeError ("can't start new thread")

			thread_start (thread)

		monkeypatch.setattr (threading.Thread, "start", start_without_watch)

		for _ in range (3):
			assert client.get ("/json/data").status == 200

		assert loop_threads () == 1

	def test_a_loop_that_can_not_start_answers_503_and_the_next_request_tries_again (self, client, monkeypatch):
		assert http_async_stop (WAIT_SECONDS) == 0
		http_async.reopen ()

		thread_start = threading.Thread.start
		failed = []

		def start_fails_once (thread):
			if ((thread.name == LOOP_THREAD) and (not failed)):
				failed.append (thread.name)
				raise RuntimeError ("can't start new thread")

			thread_start (thread)

		monkeypatch.setattr (threading.Thread, "start", start_fails_once)

		assert client.get ("/json/data").status == 503
		assert loop_threads () == 0

		assert client.get ("/json/data").status == 200
		assert loop_threads () == 1

		completed_wait (1)

	def test_a_stop_while_the_startup_runs_answers_who_waited_and_ends_the_loop (self, client, monkeypatch):
		assert http_async_stop (WAIT_SECONDS) == 0

		monkeypatch.setattr (coroutines, "HTTP_ASYNC_CANCEL_SECONDS", CANCEL_SECONDS)
		http_async.on_startup (startup_slow)

		try:
			http_async.reopen ()

			statuses = []
			waiting = threading.Thread (target=status_get, args=(client, "/json/data", statuses))
			waiting.start ()
			time.sleep (CANCEL_SECONDS)

			assert http_async_stop (0.05) == 0

			waiting.join ()
			assert statuses == [503]

			limit = time.monotonic () + WAIT_SECONDS
			while (loop_threads () and (time.monotonic () < limit)):
				time.sleep (0.01)

			assert loop_threads () == 0
			assert http_async.count () == 0

			# its handler still had it: it was never deferred
			completed_wait (0)

		finally:
			http_async.startup.clear ()
			http_async.start ()

		assert client.get ("/json/data").status == 200
