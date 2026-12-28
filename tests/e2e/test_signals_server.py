"""The signals of a cerver_start () in the main thread, with a thread for each connection.

The bug these tests fixed: python calls a handler once cerver_start () returns, and only the interruption of accept ()
made it return. With clients that connect all the time a connection took its place in 1 of each 3 or 4 signals, and the
process went on until it was killed.
"""

import os
import pty
import pytest
import signal
import subprocess
import time
from pathlib import Path

from e2e.conftest import POLL_SECONDS
from e2e.conftest import READY_SECONDS
from e2e.conftest import STOP_SECONDS
from e2e.conftest import output
from e2e.conftest import port_is_open
from e2e.conftest import start
from e2e.conftest import stop
from e2e.conftest import wait_listening

pytestmark = [pytest.mark.e2e]

SIGNALS_SCRIPT = Path (__file__).parent / "signals.py"

SERVE_PORT = 8260
RACE_PORT = 8270

# without the fix all of them stopped in 1 of 100 runs
ROUNDS = 12
CLIENTS = 4

RACE_SECONDS = 64

TERMINAL_PORT = 8261
CTRL_C = b"\x03"

def _start (mode: str, port: int):
	return start (["python3", "-u", str (SIGNALS_SCRIPT), mode, str (port)])

@pytest.fixture
def clients ():
	processes = [_start ("clients", SERVE_PORT) for _ in range (CLIENTS)]

	yield

	for process in processes:
		process.kill ()
		process.wait ()

class TestSignals:

	def test_no_signal_is_lost_with_clients_that_connect_all_the_time (self, clients):
		codes = []

		for index in range (ROUNDS):
			process = _start ("serve", SERVE_PORT)

			assert wait_listening (process, SERVE_PORT), output (process)

			codes.append (stop (process, number=(signal.SIGTERM, signal.SIGINT)[index % 2]))
			assert codes[-1] == 0, f"{codes}\n{output (process)}"

	def test_a_ctrl_c_in_a_terminal (self):
		child, terminal = pty.fork ()
		if (child == 0):
			os.execvp ("python3", ["python3", "-u", str (SIGNALS_SCRIPT), "serve", str (TERMINAL_PORT)])

		ready = time.monotonic () + READY_SECONDS
		while ((time.monotonic () < ready) and (not port_is_open (TERMINAL_PORT))):
			time.sleep (POLL_SECONDS)

		os.write (terminal, CTRL_C)

		code = None
		end = time.monotonic () + STOP_SECONDS
		while ((code is None) and (time.monotonic () < end)):
			time.sleep (POLL_SECONDS)
			finished, status = os.waitpid (child, os.WNOHANG)
			code = os.waitstatus_to_exitcode (status) if (finished) else None

		if (code is None):
			os.kill (child, signal.SIGKILL)
			os.waitpid (child, 0)

		os.close (terminal)

		assert code == 0

	def test_a_signal_at_any_moment_of_the_start_stops_it (self):
		process = _start ("race", RACE_PORT)

		try:
			code = process.wait (timeout=RACE_SECONDS)

		except subprocess.TimeoutExpired:
			process.kill ()
			process.wait ()
			code = None

		assert code == 0, f"the race exited {code}:\n{output (process)}"
