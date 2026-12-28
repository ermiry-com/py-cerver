"""What a client, a handler or a signal can do to an application, that must not leave it wrong for the next one."""

import gc
import json
import logging
import os
import signal
import socket
import threading
import time
from threading import Thread

import pytest

from cerver.http import HttpApp
from cerver.http import HttpAppError
from cerver.http import app as app_module
from cerver.http import bindings

from shared import fetch
from shared import fetch_json
from shared import wait_until

def exchange_raw (app, data, seconds=1):
	"""Sends bytes in one connection, returns everything that it receives until it is quiet."""
	received = b""
	with socket.create_connection (("127.0.0.1", app.port), timeout=10) as connection:
		connection.sendall (data)
		connection.settimeout (seconds)

		try:
			while (piece := connection.recv (65536)):
				received += piece

		except TimeoutError:
			pass

	return received

@pytest.mark.parametrize ("status", [204, 304])
@pytest.mark.parametrize ("kind", ["json", "text", "bytes", "file"])
def test_status_without_body (make_app, tmp_path, status, kind):
	"""A 204 and a 304 are sent without the body that the handler gave."""
	(tmp_path / "file").write_bytes (b"UNEXPECTED")

	app = make_app ()

	@app.get ("/empty")
	def empty (context):
		context.status = status
		context.set_header ("X-Kept", "1")
		{
			"json": lambda: context.send_json ("UNEXPECTED"),
			"text": lambda: context.send_text ("UNEXPECTED"),
			"bytes": lambda: context.send_bytes (b"UNEXPECTED"),
			"file": lambda: context.send_file (tmp_path / "file")
		}[kind] ()

	app.get ("/next") (lambda context: "next")
	app.start ()

	request = b"GET %s HTTP/1.1\r\nHost: test\r\n\r\n"
	received = exchange_raw (app, request % b"/empty" + request % b"/next")

	assert (b"UNEXPECTED" not in received)
	head, _, rest = received.partition (b"\r\n\r\n")
	assert (head.startswith (b"HTTP/1.1 %d " % status))
	assert (b"X-Kept: 1" in head)
	assert (rest.startswith (b"HTTP/1.1 200 "))
	assert (rest.endswith (b"\r\n\r\nnext"))

@pytest.mark.parametrize ("escaped", ["\\ud800", "\\udc80", "a\\udfffb"])
def test_surrogates_of_a_client (make_app, escaped):
	"""A value that a client sent is answered with valid JSON, it does not break the ones that read it later."""
	app = make_app ()
	values = []

	@app.post ("/")
	def handler (context):
		values.append (context.json ())
		return values

	app.get ("/text") (lambda context: values[0])
	app.start ()

	body = f'"{escaped}"'.encode ()
	status, _, data = fetch (app, "/", "POST", body)

	assert (status == 200)
	assert (json.loads (data.decode ("utf-8")) == [json.loads (body)])

	status, _, data = fetch (app, "/text")
	assert ((status, "?" in data.decode ("utf-8")) == (200, True))

@pytest.mark.parametrize ("body", [b"[" * 200000, b"NaN", b'{"a": -Infinity}', b'"\xff"', b'"\xed\xa0\x80"'])
def test_json_of_a_client_invalid (make_app, body):
	app = make_app ()

	@app.post ("/")
	def handler (context):
		with pytest.raises (ValueError):
			context.json ()

		return "refused"

	app.start ()

	assert (fetch (app, "/", "POST", body)[::2] == (200, b"refused"))

def test_json_not_finite (make_app):
	"""NaN is not JSON, a client could not read it."""
	app = make_app ()
	app.get ("/") (lambda context: {"value": float ("nan")})
	app.start ()

	assert (fetch (app, "/")[0] == 500)

class EmptyStore:
	"""An authentication that is false while it is empty."""

	def __len__ (self):
		return 0

	def __call__ (self, context):
		return None

def test_auth_that_is_false (make_app):
	app = make_app (auth=EmptyStore ())
	group = app.group ("/group", auth=EmptyStore ())

	app.get ("/app") (lambda context: "open")
	app.get ("/route", auth=EmptyStore ()) (lambda context: "open")
	group.get ("/in") (lambda context: "open")
	app.start ()

	assert ([fetch (app, path)[0] for path in ("/app", "/route", "/group/in")] == [401, 401, 401])

def test_auth_that_returns_false (make_app):
	"""What compares a token returns False, that is not a user."""
	app = make_app (auth=lambda context: context.header ("Authorization") == "secret")
	app.get ("/") (lambda context: "open")
	app.start ()

	assert (fetch (app, "/")[0] == 401)
	assert (fetch (app, "/", headers={"Authorization": "secret"})[0] == 200)

def test_coroutines_refused ():
	"""A coroutine or a generator is not None: it would authenticate everybody."""
	async def method (context):
		return None

	class Callable:
		async def __call__ (self, context):
			return None

	async def stream (context):
		yield None

	def generator (context):
		yield None

	for refused in (method, Callable (), stream, generator, "text"):
		app = HttpApp ()
		for add in (
			lambda: HttpApp (auth=refused), lambda: app.group ("/", auth=refused), lambda: app.before (refused),
			lambda: app.get ("/", auth=refused), lambda: app.get ("/") (refused)
		):
			with pytest.raises (HttpAppError):
				add ()

@pytest.mark.filterwarnings ("ignore:coroutine")
@pytest.mark.parametrize ("kind", ["coroutine", "generator", "stream"])
def test_auth_that_returns_a_coroutine (make_app, kind):
	async def coroutine (context):
		return None

	def generator (context):
		yield None

	async def stream (context):
		yield None

	method = {"coroutine": coroutine, "generator": generator, "stream": stream}[kind]

	app = make_app (auth=lambda context: method (context))
	app.get ("/") (lambda context: "open")
	app.start ()

	assert (fetch (app, "/")[0] == 500)

def test_log_that_fails (make_app):
	"""A filter of the application that raises does not end the only thread."""
	class Failing (logging.Filter):
		def filter (self, record):
			raise RuntimeError ("the filter failed")

	app = make_app (threads=1)

	@app.get ("/fails")
	def handler (context):
		raise KeyError ("handler")

	app.get ("/fine") (lambda context: "fine")
	app.start ()

	logger = logging.getLogger ("cerver")
	failing = Failing ()
	logger.addFilter (failing)
	try:
		assert (fetch (app, "/fails")[0] == 500)
		assert (fetch (app, "/fine")[::2] == (200, b"fine"))

	finally:
		logger.removeFilter (failing)

def test_answer_during_the_failure (make_app, monkeypatch):
	"""Another thread that answers while the error is prepared does not end the thread of the request."""
	app = make_app (threads=1)

	def fail (context, status, message):
		context.reset ()
		context.send_text ("another")
		context.send_json ({"error": message}, status)

	monkeypatch.setattr ("cerver.http.worker.context_fail", fail)

	@app.get ("/fails")
	def handler (context):
		raise KeyError ("handler")

	app.get ("/fine") (lambda context: "fine")
	app.start ()

	assert (fetch (app, "/fails")[0] in (200, 500))
	assert (fetch (app, "/fine")[::2] == (200, b"fine"))

def test_signals_during_run (make_app):
	"""Many signals, at any moment, end run () once and leave the handlers of before."""
	calls = []
	previous = signal.signal (signal.SIGTERM, lambda number, frame: calls.append (number))
	try:
		app = make_app ()
		app.get ("/") (lambda context: "ok")

		def send ():
			app.started.wait (10)
			for _ in range (50):
				os.kill (os.getpid (), signal.SIGTERM)
				time.sleep (0.002)

		sender = Thread (target=send)
		sender.start ()
		app.run ()
		sender.join (20)

		calls.clear ()
		os.kill (os.getpid (), signal.SIGTERM)
		wait_until (lambda: calls)

	finally:
		signal.signal (signal.SIGTERM, previous)

def test_stop_inside_of_the_stop (make_app, monkeypatch):
	"""The handler of a signal of the application can call stop () while the same thread is in it."""
	app = make_app ()
	app.start ()

	delete = bindings.cerver_http_pool_delete_external
	teardown = bindings.cerver_teardown
	deleted = []

	def nested_teardown (cerver):
		app.stop ()
		return teardown (cerver)

	monkeypatch.setattr (bindings, "cerver_teardown", nested_teardown)
	monkeypatch.setattr (bindings, "cerver_http_pool_delete_external", lambda pool: deleted.append (pool) or delete (pool))

	app.stop ()

	assert (len (deleted) == 1)
	assert (deleted[0])

def test_stop_inside_of_the_start (make_app, monkeypatch):
	app = make_app ()
	create = bindings.cerver_http_pool_create_external

	def nested_create (http, name):
		app.stop ()
		return create (http, name)

	monkeypatch.setattr (bindings, "cerver_http_pool_create_external", nested_create)

	app.start ()

	assert ((app.cerver, app.pool, app.queue) == (None, None, None))
	assert (app not in app_module.live_applications)

def test_stop_before_the_start (make_app):
	app = make_app ()
	app.stop ()
	app.start ()

	with pytest.raises (OSError):
		fetch (app, "/")

def test_thread_interrupted_while_it_starts (make_app, monkeypatch):
	"""A KeyboardInterrupt in the start of a thread: it exists, and the stop waits for it."""
	started = []
	start = Thread.start

	def interrupted_start (thread):
		start (thread)
		if (thread.name.startswith ("web-")):
			started.append (thread)
			if (len (started) == 3):
				raise KeyboardInterrupt

	alive = []
	delete = bindings.cerver_http_pool_delete_external

	def checked_delete (pool):
		alive.extend (thread for thread in started if (thread.is_alive ()))
		return delete (pool)

	monkeypatch.setattr (Thread, "start", interrupted_start)
	monkeypatch.setattr (bindings, "cerver_http_pool_delete_external", checked_delete)

	app = make_app ()
	with pytest.raises (KeyboardInterrupt):
		app.start ()

	# a thread that is alive would use the pool that was released
	assert (len (started) == 3)
	assert (not alive)
	assert (not any (thread.is_alive () for thread in started))

def test_file_that_does_not_exist (make_app, tmp_path):
	"""The headers of a file are not of its 404: it would be kept by the caches."""
	app = make_app ()

	@app.get ("/")
	def handler (context):
		context.set_header ("Cache-Control", "max-age=31536000")
		context.send_file (tmp_path / "missing" if (context.query.get ("missing")) else tmp_path)

	app.start ()

	for path in ("/?missing=1", "/"):
		status, headers, _ = fetch (app, path)
		assert ((status, headers["Cache-Control"]) == (404, None))

@pytest.mark.parametrize ("settings", [
	{"loops": -1}, {"drain_timeout": -1}, {"queue_timeout": -1}, {"max_body_size": -1}, {"request_timeout": -1},
	{"send_timeout": -1}
])
def test_settings_invalid (settings):
	with pytest.raises (HttpAppError):
		HttpApp (**settings)

def test_health_without_its_slash (make_app):
	app = make_app (health="health", ready="ready/")
	app.start ()

	assert ([fetch (app, path)[0] for path in ("/health", "/ready")] == [200, 200])

def test_client_that_does_not_read (make_app):
	"""The thread of a client that does not read its response is free after the timeout of the send."""
	app = make_app (threads=1, send_timeout=1)
	app.get ("/large") (lambda context: b"a" * (64 << 20))
	app.get ("/fine") (lambda context: "fine")
	app.start ()

	with socket.socket () as connection:
		connection.setsockopt (socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
		connection.connect (("127.0.0.1", app.port))
		connection.sendall (b"GET /large HTTP/1.1\r\nHost: test\r\n\r\n")
		time.sleep (0.3)

		start = time.monotonic ()
		assert (fetch (app, "/fine")[::2] == (200, b"fine"))
		assert (time.monotonic () - start < 8)
