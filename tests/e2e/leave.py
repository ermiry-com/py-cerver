"""The web servers with a stop delay (cerver 2.3), started by test_leave.py as subprocesses.

run <port> <milliseconds>: cerver_run () starts the cerver in another thread and waits for the signals in the main one.

main <port> <milliseconds>: cerver_start () runs in the main thread, where Python only calls the handler of a signal
once cerver_start () returns.
"""

import asyncio
import signal
import sys

from cerver import cerver_create_web
from cerver import cerver_run
from cerver import cerver_set_handler_type
from cerver import cerver_set_reusable_address_flags
from cerver import cerver_set_stop_delay
from cerver import cerver_set_thpool_n_threads
from cerver import cerver_shutdown
from cerver import cerver_start
from cerver import cerver_teardown
from cerver.http import http_async_stop
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_ready_route
from cerver.http import http_group
from cerver.http import http_json

from handler import handler_type
from handler import keep_alive_configure

SERVER_NAME = b"pycerver-leave"
SERVER_THREADS = 2
SERVER_CONNECTION_QUEUE = 16

MODE_RUN = "run"
MODE_MAIN = "main"

ASYNC_SECONDS = 0.05

def _create (port: int, milliseconds: int) -> int:
	cerver = cerver_create_web (SERVER_NAME, port, SERVER_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, handler_type ())
	cerver_set_thpool_n_threads (cerver, SERVER_THREADS)
	cerver_set_reusable_address_flags (cerver, True)
	cerver_set_stop_delay (cerver, milliseconds)

	http_cerver = http_cerver_get (cerver)
	keep_alive_configure (http_cerver)
	http_cerver_set_ready_route (http_cerver, b"/ready")

	group = http_group (http_cerver, "api")

	@group.get ("plain")
	@http_json
	def plain (http_receive, request):
		return {"plain": True}

	@group.get ("async")
	@http_json
	async def waits (http_receive, request):
		await asyncio.sleep (ASYNC_SECONDS)
		return {"async": True}

	return cerver

def _run (cerver: int) -> int:
	return cerver_run (cerver)

def _main (cerver: int) -> int:
	for number in (signal.SIGINT, signal.SIGTERM):
		signal.signal (number, lambda signum, frame: cerver_shutdown (cerver))

	result = cerver_start (cerver)
	http_async_stop ()

	return result | cerver_teardown (cerver)

MODES = {MODE_RUN: _run, MODE_MAIN: _main}

def main (mode: str, port: int, milliseconds: int) -> int:
	return MODES[mode] (_create (port, milliseconds))

if __name__ == "__main__":
	sys.exit (main (sys.argv[1], int (sys.argv[2]), int (sys.argv[3])))
