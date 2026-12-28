import os
import signal
import subprocess
import sys
import threading
from collections import Counter
from http.client import HTTPConnection
from types import SimpleNamespace

import pytest

from shared import backend_in_use
from shared import fetch
from shared import fetch_json
from shared import free_port
from shared import wait_until

HEADERS = {"Authorization": "Bearer demo"}

@pytest.fixture
def example (tmp_path):
	"""Runs the example in its own process. Its log goes to a file: a pipe that nobody reads stops who writes in it."""
	log = tmp_path / "log"
	port = free_port ()
	with log.open ("w") as output:
		process = subprocess.Popen (
			[sys.executable, "../examples/items.py"], env={**os.environ, "PORT": str (port)},
			stdout=output, stderr=subprocess.STDOUT
		)

	server = SimpleNamespace (port=port, process=process, log=log)

	def is_ready ():
		assert (process.poll () is None), log.read_text (errors="replace")
		try:
			return fetch (server, "/ready")[0] == 200

		except OSError:
			return False

	wait_until (is_ready)
	assert (backend_in_use (process.pid))

	yield server

	if (process.poll () is None):
		process.kill ()

	process.wait ()

def test_items (example):
	assert (fetch_json (example, "/api/items")[0] == 401)
	assert (fetch_json (example, "/api/items", "POST", "{}", HEADERS) == (400, {"error": "An item needs a name!"}))

	item = {"id": 1, "name": "first", "user": "demo"}
	assert (fetch_json (example, "/api/items", "POST", '{"name": "first"}', HEADERS) == (201, item))
	assert (fetch_json (example, "/api/items/1", headers=HEADERS) == (200, item))
	assert (fetch_json (example, "/api/items/2", headers=HEADERS)[0] == 404)
	assert (fetch_json (example, "/api/items", headers=HEADERS) == (200, {"items": [item]}))

@pytest.mark.parametrize ("number", [signal.SIGTERM, signal.SIGINT])
def test_signal_under_load (example, number):
	"""A signal in the middle of the load: what is answered is complete, and the process ends with 0."""
	counts = Counter ()
	stopping = threading.Event ()

	def client ():
		connection = HTTPConnection ("127.0.0.1", example.port, timeout=10)
		while (True):
			try:
				connection.request ("GET", "/api/items", headers=HEADERS)
				response = connection.getresponse ()
				complete = (response.status == 200) and (response.read () == b'{"items":[]}')
				counts["ok" if (complete) else f"bad {response.status}"] += 1

			except OSError:
				counts["cut" if (stopping.is_set ()) else "early"] += 1
				return

			except Exception as error:
				counts["cut" if (stopping.is_set ()) else repr (error)] += 1
				return

	clients = [threading.Thread (target=client) for _ in range (8)]
	for thread in clients:
		thread.start ()

	wait_until (lambda: (counts["ok"] > 2000) or (not any (thread.is_alive () for thread in clients)))
	assert (counts["ok"] > 2000), counts
	stopping.set ()
	example.process.send_signal (number)

	example.process.wait (timeout=30)
	output = example.log.read_text (errors="replace")
	for thread in clients:
		thread.join ()

	assert (example.process.returncode == 0), output
	assert (set (counts) <= {"ok", "cut", "bad 503"}), counts
	assert ("Traceback" not in output)
