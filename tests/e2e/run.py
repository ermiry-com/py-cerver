"""The web servers that cerver_run () stops, started by test_run.py as subprocesses.

serve <port>: one cerver that answers GET /api/run until SIGINT or SIGTERM.

race <port>: RACE_ROUNDS cervers in a row, each one stopped by a signal that the process sends to
itself a bit later in every round: from right after cerver_run () installed its handlers, before
the cerver started, to when it already waits in accept (). The process exits 0 only when every
round stopped in time and without errors, a lost signal hangs it.

lines <port>: LINES_ROUNDS cervers in a row, each one gets its signal a line of python later than the one
before, while cerver_run () waits. A handler that needs a lock that the main thread has hangs it.
"""

import os
import signal
import sys
import threading
import time
from ctypes import c_void_p

from cerver import cerver_create_web
from cerver import cerver_run
from cerver import cerver_set_handler_type
from cerver import cerver_set_reusable_address_flags
from cerver import cerver_set_thpool_n_threads
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_cerver_get
from cerver.http import http_send_response
from cerver.http.decorators import HttpGroup

from handler import handler_type
from handler import keep_alive_configure

SERVER_NAME = b"pycerver-run"
SERVER_THREADS = 2
SERVER_CONNECTION_QUEUE = 16

MODE_SERVE = "serve"
MODE_RACE = "race"
MODE_LINES = "lines"

RACE_ROUNDS = 16
RACE_STEP_SECONDS = 0.002
RACE_POLL_SECONDS = 0.0005

LINES_ROUNDS = 48
LINES_POLL_SECONDS = 0.005

# a signal per round, both of the ones that cerver_run () handles
RACE_SIGNALS = (signal.SIGINT, signal.SIGTERM)

def _create (port: int) -> c_void_p:
	cerver = cerver_create_web (SERVER_NAME, port, SERVER_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, handler_type ())
	cerver_set_thpool_n_threads (cerver, SERVER_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	keep_alive_configure (http_cerver_get (cerver))

	group = HttpGroup.create (http_cerver_get (cerver), "api")

	@group.get ("run")
	def run_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"run": True})

	return cerver

def _serve (port: int) -> int:
	return cerver_run (_create (port))

def _signal_later (number: int, original, delay: float) -> None:
	"""Waits until cerver_run () replaced the handler of the signal, then sends it after the delay."""
	while (signal.getsignal (number) is original):
		time.sleep (RACE_POLL_SECONDS)

	time.sleep (delay)
	os.kill (os.getpid (), number)

def _race_round (port: int, round_index: int) -> int:
	number = RACE_SIGNALS[round_index % len (RACE_SIGNALS)]

	sender = threading.Thread (
		target=_signal_later,
		args=(number, signal.getsignal (number), round_index * RACE_STEP_SECONDS),
		daemon=True
	)

	sender.start ()

	result = cerver_run (_create (port))
	sender.join ()

	return result

def _race (port: int) -> int:
	result = 0
	for round_index in range (RACE_ROUNDS):
		result |= _race_round (port + round_index, round_index)

	return result

def _lines_round (port: int, line: int) -> int:
	module = sys.modules["cerver.core.run"]
	wait = module.cerver_run_wait
	left = line

	def trace (frame, event, argument):
		nonlocal left
		left -= (event == "line")
		if (left > 0):
			return trace

		# python only runs the handler at once without the trace
		sys.settrace (None)
		frame.f_trace = None
		os.kill (os.getpid (), signal.SIGTERM)

	def traced_wait (*arguments):
		sys.settrace (trace)
		wait (*arguments)
		sys.settrace (None)

	module.cerver_run_wait = traced_wait
	result = cerver_run (_create (port))
	module.cerver_run_wait = wait

	return result

def _lines (port: int) -> int:
	# with a short wait its lines run many times
	sys.modules["cerver.core.run"].CERVER_RUN_POLL_SECONDS = LINES_POLL_SECONDS

	result = 0
	for line in range (1, LINES_ROUNDS + 1):
		result |= _lines_round (port, line)

	return result

MODES = {MODE_SERVE: _serve, MODE_RACE: _race, MODE_LINES: _lines}

def main (mode: str, port: int) -> int:
	return MODES[mode] (port)

if __name__ == "__main__":
	sys.exit (main (sys.argv[1], int (sys.argv[2])))
