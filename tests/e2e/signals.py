"""The web servers that a signal stops while their cerver_start () runs in the main thread, started by test_signals_server.py.

serve <port>: a cerver until SIGINT or SIGTERM. It exits 0 only if the handler of
the signal was called.

race <port>: RACE_ROUNDS cervers in a row, each one gets its signal a bit later than the one before, from before it
started to when it accepts connections. A lost signal hangs it.

children <port>: the cerver of serve. GET /api/children says if terminate () stops a process that is created in the
handler, and one of an executor that unblocks the signals, like the ones of the guide.

terminal <port>: the cerver of serve in a session of its own, whose terminal is its standard input.

clients <port>: connects and sends a request without a pause until it is killed.

With events at the end the cerver has event loops, instead of a thread for each connection.
"""

import os
import signal
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import CERVER_HANDLER_TYPE_THREADS
from cerver import cerver_create_web
from cerver import cerver_set_handler_type
from cerver import cerver_set_reusable_address_flags
from cerver import cerver_set_thpool_n_threads
from cerver import cerver_shutdown
from cerver import cerver_start
from cerver import cerver_teardown
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_json

SERVER_NAME = b"pycerver-signals"
SERVER_ADDRESS = "127.0.0.1"
SERVER_THREADS = 2
SERVER_CONNECTION_QUEUE = 128

STOPS = (signal.SIGINT, signal.SIGTERM)

RACE_ROUNDS = 32
RACE_STEP_SECONDS = 0.001

REQUEST = b"GET /api/signals HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"
REQUEST_SECONDS = 1
RESPONSE_SIZE = 4096

NOT_CALLED = 9

MODELS = {"threads": CERVER_HANDLER_TYPE_THREADS, "events": CERVER_HANDLER_TYPE_EVENTS}

CHILD = ("sleep", "32")
CHILD_SECONDS = 2

called = []

def _signals_unblock () -> None:
	signal.pthread_sigmask (signal.SIG_UNBLOCK, STOPS)

processes = ThreadPoolExecutor (SERVER_THREADS, initializer=_signals_unblock)

def _child_stops () -> bool:
	"""Returns if terminate () stops a process that this thread creates."""
	with subprocess.Popen (CHILD) as child:
		child.terminate ()

		try:
			child.wait (CHILD_SECONDS)
			stops = True

		except subprocess.TimeoutExpired:
			child.kill ()
			stops = False

	return stops

def _serve (port: int, model: str = "threads") -> int:
	cerver = cerver_create_web (SERVER_NAME, port, SERVER_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, MODELS[model])
	cerver_set_thpool_n_threads (cerver, SERVER_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	group = http_group (http_cerver_get (cerver), "api")

	@group.get ("signals")
	@http_json
	def signals (http_receive, request):
		return {"signals": True}

	@group.get ("children")
	@http_json
	def children (http_receive, request):
		return {"handler": _child_stops (), "executor": processes.submit (_child_stops).result ()}

	def stop (number, frame) -> None:
		called.append (number)
		cerver_shutdown (cerver)

	for number in STOPS:
		signal.signal (number, stop)

	result = cerver_start (cerver) | cerver_teardown (cerver)

	return result if (called) else NOT_CALLED

def _terminal (port: int, model: str = "threads") -> int:
	os.login_tty (sys.stdin.fileno ())

	return _serve (port, model)

def _race (port: int, model: str = "threads") -> int:
	result = 0

	for index in range (RACE_ROUNDS):
		for number in STOPS:
			signal.signal (number, signal.SIG_IGN)

		called.clear ()

		def send (seconds: float = index * RACE_STEP_SECONDS, number: int = STOPS[index % len (STOPS)]) -> None:
			while (signal.getsignal (signal.SIGTERM) is signal.SIG_IGN):
				time.sleep (RACE_STEP_SECONDS / 10)

			time.sleep (seconds)
			os.kill (os.getpid (), number)

		sender = threading.Thread (target=send, daemon=True)
		sender.start ()
		result |= _serve (port + index, model)
		sender.join ()

	return result

def _clients (port: int) -> int:
	while (True):
		try:
			with socket.create_connection ((SERVER_ADDRESS, port), REQUEST_SECONDS) as connection:
				connection.sendall (REQUEST)
				while (connection.recv (RESPONSE_SIZE)):
					pass

		# the cerver stopped or it did not start yet
		except OSError:
			pass

MODES = {"serve": _serve, "children": _serve, "terminal": _terminal, "race": _race, "clients": _clients}

if __name__ == "__main__":
	sys.exit (MODES[sys.argv[1]] (int (sys.argv[2]), *sys.argv[3:]))
