import gc
import socket
import sys
import threading
from collections import Counter

import numpy
import pytest

from cerver.http import HttpAppError
from cerver.http import HttpContext
from cerver.http import HttpContextError
from cerver.http.worker import retained_check

from shared import fetch
from shared import wait_until

# what can be read of a request that ended
READABLE = {"route", "views"}

METHODS = {
	"header": ("Host",), "set_header": ("X-A", "1"), "add_header": ("X-A", "1"), "send_text": ("a",),
	"send_json": ({},), "send_bytes": (b"a",), "send_file": ("/etc/hosts",)
}

def context_uses (context):
	"""Returns a call for each property and method of a context."""
	uses = {}
	for name in dir (HttpContext):
		if ((name.startswith ("_")) or (name in READABLE)):
			continue

		if (callable (getattr (HttpContext, name))):
			uses[name] = lambda name=name: getattr (context, name) (*METHODS.get (name, ()))

		else:
			uses[name] = lambda name=name: getattr (context, name)

	for name, value in (("status", 200), ("user", None), ("state", None)):
		uses[f"set {name}"] = lambda name=name, value=value: setattr (context, name, value)

	return uses

def test_ended_context (make_app):
	kept = []

	app = make_app ()
	app.post ("/") (lambda context: kept.append (context) or "kept")
	app.start ()

	assert (fetch (app, "/", "POST", b"body")[2] == b"kept")

	uses = context_uses (kept[0])
	assert (len (uses) > 24)

	for name, use in uses.items ():
		with pytest.raises (HttpContextError):
			use ()
			pytest.fail (f"{name} worked")

@pytest.fixture
def fast_switches ():
	"""Changes of thread much more often, for the races: the default is 5 ms."""
	interval = sys.getswitchinterval ()
	sys.setswitchinterval (0.00001)

	yield

	sys.setswitchinterval (interval)

def test_ended_context_from_threads (make_app, fast_switches):
	"""Other threads use the contexts while their requests end: each use works or raises HttpContextError."""
	app = make_app ()
	shared = [None]
	errors = []
	counts = Counter ()
	ends = threading.Event ()

	@app.post ("/:id")
	def handler (context):
		shared[0] = context
		threading.Event ().wait (0.001)
		return {"id": context.params["id"]}

	def use ():
		while (not ends.is_set ()):
			context = shared[0]
			if (context is None):
				continue

			for name, call in (
				("params", lambda: context.params["id"]), ("query", lambda: context.query),
				("body", lambda: bytes (context.body)), ("header", lambda: context.header ("Host"))
			):
				try:
					value = call ()
					assert ((name != "body") or (value == b"b" * 5000)), value[:20]
					counts["worked"] += 1

				except HttpContextError:
					counts["ended"] += 1

				except BaseException as error:
					errors.append (error)
					return

	users = [threading.Thread (target=use) for _ in range (3)]
	app.start ()
	for user in users:
		user.start ()

	for index in range (400):
		assert (fetch (app, f"/{index}", "POST", b"b" * 5000)[0] == 200)

	ends.set ()
	for user in users:
		user.join ()

	assert (not errors)
	assert ((counts["worked"]) and (counts["ended"]))

def test_kept_views (make_app):
	"""A slice and an array keep their bytes while other requests use the memory of cerver."""
	kept = []

	app = make_app (threads=2)

	@app.post ("/keep")
	def keep (context):
		kept.append ((context.body[100:200], numpy.frombuffer (context.body, dtype=numpy.uint8)))
		return "kept"

	app.post ("/other") (lambda context: {"size": len (context.body)})
	app.start ()

	data = [bytes ([65 + index]) * 9000 for index in range (4)]
	for body in data:
		assert (fetch (app, "/keep", "POST", body)[0] == 200)

	for _ in range (200):
		assert (fetch (app, "/other", "POST", b"z" * 9000)[0] == 200)

	for body, (piece, array) in zip (data, kept):
		assert (bytes (piece) == body[100:200])
		assert (array.tobytes () == body)

		with pytest.raises (TypeError):
			piece[0] = 1

	del piece, array

	wait_until (lambda: len (app.retained) == 4)
	contexts = [context for context, _, _ in app.retained]
	assert (all (context.views == 2 for context in contexts))

	kept.clear ()
	gc.collect ()
	assert (not any (context.views for context in contexts))

	retained_check (app.retained)
	assert (not app.retained)

def test_retained_is_logged (make_app, monkeypatch, caplog):
	monkeypatch.setattr ("cerver.http.worker.RETAINED_SECONDS", 0)
	kept = []

	app = make_app ()
	app.post ("/keep") (lambda context: kept.append (context.body) or "kept")
	app.start ()

	fetch (app, "/keep", "POST", b"body")
	wait_until (lambda: "left a view of its body" in caplog.text)
	threading.Event ().wait (2.5)

	assert (caplog.text.count ("left a view of its body") == 1)
	kept.clear ()

def test_queue_full_and_expired (make_app):
	"""Every request is answered: by Python, or with the 503 of a full queue or of one that waited too much."""
	release = threading.Event ()
	handled = []

	app = make_app (threads=1, queue_size=3, queue_timeout=1)

	@app.get ("/")
	def handler (context):
		handled.append (1)
		release.wait (20)
		return "ok"

	app.start ()

	statuses = []
	clients = [threading.Thread (target=lambda: statuses.append (fetch (app, "/")[0])) for _ in range (10)]

	clients[0].start ()
	wait_until (lambda: handled)
	for client in clients[1:]:
		client.start ()

	# the ones without a place do not wait
	wait_until (lambda: len (statuses) >= 6)
	assert (set (statuses) == {503})

	threading.Event ().wait (2.5)
	release.set ()
	for client in clients:
		client.join ()

	assert (Counter (statuses) == {200: 1, 503: 9})
	assert (len (handled) == 1)

def test_client_leaves (make_app):
	release = threading.Event ()
	handled = []

	app = make_app (threads=1)
	app.get ("/") (lambda context: handled.append (1) or release.wait (20) and "ok")
	app.start ()

	sockets = [socket.create_connection (("127.0.0.1", app.port)) for _ in range (5)]
	for client in sockets:
		client.sendall (b"GET / HTTP/1.1\r\nHost: a\r\n\r\n")

	wait_until (lambda: handled)
	for client in sockets:
		client.close ()

	release.set ()
	assert (fetch (app, "/")[::2] == (200, b"ok"))

def test_stop_with_requests (make_app):
	"""A stop answers what was received: what waited runs before the threads end."""
	app = make_app (threads=2)
	started = threading.Event ()

	@app.get ("/")
	def handler (context):
		started.set ()
		threading.Event ().wait (0.1)
		return "ok"

	app.start ()

	statuses = []
	clients = [threading.Thread (target=lambda: statuses.append (fetch (app, "/")[0])) for _ in range (12)]
	for client in clients:
		client.start ()

	started.wait (10)
	threading.Event ().wait (0.1)
	app.stop ()

	for client in clients:
		client.join ()

	assert (statuses == [200] * 12)
	assert (not any (worker.is_alive () for worker in app.workers))
	assert (app.queue is None)

def test_stop_from_handler (make_app):
	app = make_app ()
	seen = []

	@app.get ("/")
	def handler (context):
		with pytest.raises (HttpAppError) as error:
			app.stop ()

		seen.append (error)
		return "ok"

	app.start ()

	assert (fetch (app, "/")[2] == b"ok")
	assert (seen)
