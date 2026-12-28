"""What must not break an application: errors that can not be sent, stops at the same time, threads that do not start."""

import gc
import signal
import sys
import threading
import time
from http.client import HTTPException
from threading import Thread

import pytest

from cerver.http import HttpAppError
from cerver.http import HttpContextError
from cerver.http import HttpError
from cerver.http import bindings
from cerver.http.app import AppThread
from cerver.http.worker import worker_run

from shared import fetch
from shared import fetch_json
from shared import wait_until

def fail (error):
	"""Raises an error, for a handler in one line."""
	raise error

def fetch_quietly (app, path):
	"""Makes a request whose connection can be cut before its response."""
	try:
		fetch (app, path)

	except (OSError, HTTPException):
		pass

def test_errors_that_are_not_text (make_app):
	"""An error that can not be encoded does not end the only thread."""
	app = make_app (threads=1)

	app.get ("/surrogate") (lambda context: fail (HttpError (400, "bad \ud800")))
	app.get ("/object") (lambda context: fail (HttpError (400, ValueError ("an object"))))
	app.get ("/value") (lambda context: {"value": "\ud800"})
	app.get ("/fine") (lambda context: "fine")
	app.start ()

	assert (fetch_json (app, "/surrogate") == (400, {"error": "bad ?"}))
	assert (fetch_json (app, "/object") == (400, {"error": "an object"}))
	assert (fetch_json (app, "/value") == (200, {"value": "\ud800"}))
	assert (fetch (app, "/fine")[::2] == (200, b"fine"))

def test_failed_exchange (make_app, monkeypatch):
	"""A thread goes on after an error of the queue, like one of memory."""
	app = make_app (threads=1)
	app.get ("/") (lambda context: "fine")
	app.start ()

	queue = app.queue
	failures = [MemoryError ()]

	class Failing:
		def exchange (self, context, milliseconds):
			taken = queue.exchange (context, milliseconds)
			if ((failures) and (taken)):
				# the error that is logged has this frame, and it would keep the request
				taken = None
				raise failures.pop ()

			return taken

	worker = Thread (target=worker_run, args=(Failing (), app.routes, app.retained))
	worker.start ()

	for _ in range (20):
		assert (fetch (app, "/")[0] in (200, 500))

	wait_until (lambda: (not failures) or (fetch (app, "/") is None))
	assert (worker.is_alive ())

	app.stop ()
	worker.join (5)
	assert (not worker.is_alive ())

def test_stops_at_the_same_time (make_app, monkeypatch):
	"""The cerver is released once, and every stop returns when it was."""
	released = []
	teardown = bindings.cerver_teardown

	def slow_teardown (cerver):
		released.append (cerver)
		time.sleep (0.2)

		# a second release of the same cerver would use its memory
		return teardown (cerver) if (released.count (cerver) == 1) else 1

	monkeypatch.setattr (bindings, "cerver_teardown", slow_teardown)

	app = make_app ()
	errors = []

	def call (method):
		try:
			method ()
			assert (app.queue is None)

		except BaseException as error:
			errors.append (error)

	runner = Thread (target=call, args=(app.run,))
	runner.start ()
	wait_until (lambda: app.started.is_set ())

	stops = [Thread (target=call, args=(app.stop,)) for _ in range (3)]
	for stop in stops:
		stop.start ()

	for thread in (runner, *stops):
		thread.join (20)

	assert (not errors)
	assert (len (released) == 1)

@pytest.mark.parametrize ("number", [1, 3, 5])
def test_threads_that_do_not_start (make_app, monkeypatch, number):
	"""With 4 threads, the fifth one is the one of the cerver."""
	started = []

	class FailingThread (AppThread):
		def start (self):
			if (len (started) + 1 == number):
				raise RuntimeError ("can't start new thread")

			super ().start ()
			started.append (self)

	monkeypatch.setattr ("cerver.http.app.AppThread", FailingThread)

	app = make_app ()
	with pytest.raises (RuntimeError, match="new thread"):
		app.start ()

	assert (len (started) == number - 1)
	assert (not any (thread.is_alive () for thread in started))
	app.stop ()

def test_content_type_rejected (make_app):
	app = make_app ()

	@app.get ("/")
	def handler (context):
		with pytest.raises (ValueError):
			context.send_bytes (b"rejected", "a\r\nX: 1")

		assert (not context.is_answered)
		return "another"

	app.start ()

	assert (fetch (app, "/")[::2] == (200, b"another"))

def test_headers_of_a_failure (make_app):
	"""The headers that a handler set before it failed are not of the error."""
	app = make_app ()

	@app.get ("/")
	def handler (context):
		context.set_header ("Cache-Control", "max-age=100")
		context.send_bytes (b"lost", "image/png")
		raise KeyError ("late")

	app.start ()

	status, headers, _ = fetch (app, "/")
	assert (status == 500)
	assert ("Cache-Control" not in headers)
	assert (headers["Content-Type"].startswith ("application/json"))

@pytest.mark.parametrize ("name, value", [
	("", "a"), ("X Bad", "a"), ("X-Bad:", "a"), ("X-Bad", "a\n"), ("X-Bad", "a\rb"), ("X-ñ", "a"),
	("Connection", "close"), ("content-length", "1"), ("Transfer-Encoding", "chunked")
])
def test_headers_rejected (make_app, name, value):
	app = make_app ()

	@app.get ("/")
	def handler (context):
		for method in (context.set_header, context.add_header):
			with pytest.raises (ValueError):
				method (name, value)

		context.set_header ("X-Fine", "tab\tand ñ")
		return "ok"

	app.start ()

	status, headers, _ = fetch (app, "/")
	assert ((status, "X-Fine" in headers) == (200, True))

def test_headers_that_do_not_fit (make_app):
	app = make_app ()

	@app.get ("/")
	def handler (context):
		for index in range (2000):
			context.add_header (f"X-{index}", "a" * 1000)

		return "ok"

	app.get ("/fine") (lambda context: "fine")
	app.start ()

	assert (fetch (app, "/")[0] == 500)
	assert (fetch (app, "/fine")[0] == 200)

def test_late_start_failure (make_app, monkeypatch):
	"""A cerver that fails after it told that it started is an error of run ()."""
	app = make_app ()

	def start (cerver):
		app.started.set ()
		time.sleep (0.2)
		return 1

	monkeypatch.setattr (bindings, "cerver_start", start)

	with pytest.raises (HttpAppError):
		app.run ()

def test_view_kept_at_the_stop (make_app):
	"""A stop tells that a request did not end, and its bytes are still right."""
	kept = []

	app = make_app (drain_timeout=1)
	app.post ("/") (lambda context: kept.append (context.body) or "kept")
	app.start ()

	assert (fetch (app, "/", "POST", b"k" * 5000)[0] == 200)

	with pytest.raises (HttpAppError):
		app.stop ()

	assert (bytes (kept[0]) == b"k" * 5000)
	kept.clear ()

	# the cerver was left: a later stop does not say that it was released
	with pytest.raises (HttpAppError):
		app.stop ()

	app.stop = lambda: None

def test_handler_that_does_not_end (make_app, monkeypatch):
	monkeypatch.setattr ("cerver.http.app.JOIN_SECONDS", 0.2)
	release = threading.Event ()
	entered = threading.Event ()

	app = make_app (drain_timeout=1, threads=1)
	app.get ("/") (lambda context: entered.set () or release.wait (30) and "late")
	app.start ()

	statuses = []
	client = Thread (target=lambda: statuses.append (fetch (app, "/")[0]))
	client.start ()
	entered.wait (10)

	with pytest.raises (HttpAppError):
		app.stop ()

	# cerver gave the request up, its client does not wait for the handler
	client.join (10)
	assert (statuses == [503])

	release.set ()
	app.workers[0].join (10)
	assert (not app.workers[0].is_alive ())

	app.stop = lambda: None

def test_expired_waits_its_time (make_app):
	"""A request is not expired before the seconds of the queue."""
	release = threading.Event ()
	entered = threading.Event ()

	app = make_app (threads=1, queue_timeout=1)

	@app.get ("/")
	def handler (context):
		if (not entered.is_set ()):
			entered.set ()
			release.wait (10)

		return "ok"

	app.start ()

	statuses = []
	clients = [Thread (target=lambda: statuses.append (fetch (app, "/")[0])) for _ in range (2)]
	clients[0].start ()
	entered.wait (10)

	# in the last tenth of a second of the clock
	time.sleep ((1.95 - time.monotonic () % 1) % 1)
	clients[1].start ()
	time.sleep (0.5)
	release.set ()

	for client in clients:
		client.join ()

	assert (statuses == [200, 200])

def test_signal_handler_of_c (make_app, monkeypatch):
	"""A signal whose previous handler is not of Python is left alone at the end."""
	calls = []

	def fake (number, handler):
		if (handler is None):
			raise TypeError ("signal handler must be signal.SIG_IGN, signal.SIG_DFL, or a callable object")

		calls.append (number)

	monkeypatch.setattr (signal, "signal", fake)
	monkeypatch.setattr (signal, "getsignal", lambda number: None)

	app = make_app ()
	app.shutdown ()
	app.run ()

	assert (calls == [signal.SIGINT, signal.SIGTERM])

def test_retained_is_forgotten (make_app):
	kept = []

	app = make_app (threads=2)
	app.post ("/") (lambda context: kept.append (context.body) or "kept")
	app.start ()

	fetch (app, "/", "POST", b"body")
	wait_until (lambda: app.retained)
	kept.clear ()
	wait_until (lambda: not app.retained)

def test_params_with_the_collector (make_app):
	"""The collector runs code that reads the same members while they are made."""
	app = make_app ()
	contexts = []
	reads = []

	class Garbage:
		def __init__ (self):
			self.cycle = self

		def __del__ (self):
			try:
				reads.append ((contexts[-1].params["id"], contexts[-1].query["a"]))

			except HttpContextError:
				pass

	@app.get ("/:id")
	def handler (context):
		contexts.append (context)
		for _ in range (3):
			Garbage ()

		params, query = context.params, context.query
		assert ((params is context.params) and (query is context.query))
		assert (sys.getrefcount (params) <= 4)
		result = {"id": params["id"], "a": query["a"]}
		gc.collect ()

		return result

	app.start ()

	threshold = gc.get_threshold ()
	gc.set_threshold (1)
	try:
		for index in range (50):
			assert (fetch_json (app, f"/{index}?a=b") == (200, {"id": str (index), "a": "b"}))

	finally:
		gc.set_threshold (*threshold)

	assert (reads)

def test_pool_not_released (make_app, monkeypatch):
	"""A cerver that was not drained keeps its pool: the stop tells it, and the pool is not used again."""
	calls = []

	app = make_app ()
	app.start ()

	monkeypatch.setattr (bindings, "cerver_http_pool_delete_external", lambda pool: calls.append (pool) or 1)

	for _ in range (2):
		with pytest.raises (HttpAppError):
			app.stop ()

	assert (len (calls) == 1)
	app.stop = lambda: None

def test_release_interrupted (make_app, monkeypatch):
	"""A signal hides whether the pool was released: the next stop does not release it again."""
	delete = bindings.cerver_http_pool_delete_external
	released = []

	def delete_interrupted (pool):
		released.append (delete (pool))
		raise KeyboardInterrupt

	app = make_app ()
	app.start ()

	monkeypatch.setattr (bindings, "cerver_http_pool_delete_external", delete_interrupted)
	with pytest.raises (KeyboardInterrupt):
		app.stop ()

	with pytest.raises (HttpAppError):
		app.stop ()

	assert (released == [0])
	app.stop = lambda: None

def test_request_timeout_in_the_queue (make_app):
	"""A request that waits for a thread is answered when its own time ends, also with more time in the queue."""
	release = threading.Event ()
	entered = threading.Event ()

	app = make_app (threads=1, queue_timeout=60, request_timeout=2)

	@app.get ("/busy")
	def busy (context):
		entered.set ()
		release.wait (30)
		return "late"

	app.get ("/") (lambda context: "ok")
	app.start ()

	client = Thread (target=lambda: fetch_quietly (app, "/busy"))
	client.start ()
	entered.wait (10)

	start = time.monotonic ()
	try:
		assert (fetch (app, "/")[0] == 503)
		assert (time.monotonic () - start < 10)

	finally:
		release.set ()
		client.join (20)

	assert (fetch (app, "/")[::2] == (200, b"ok"))
