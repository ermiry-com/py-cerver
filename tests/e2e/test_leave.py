"""The stop in two steps (cerver_set_stop_delay (), cerver 2.3) of a real process that gets its signals.

What these tests pin:
- after the first signal the ready route answers 503 and every other request is still answered, for the whole delay
- a second signal ends the wait, cerver_run () gives it to the cerver
- the async handlers still run in the delay: their loop is stopped after it
- without a delay a cerver stops at once, also with a second signal
"""

import http.client
import pytest
import signal
import time
from pathlib import Path

from e2e.conftest import SERVER_ADDRESS
from e2e.conftest import STOP_SECONDS
from e2e.conftest import output
from e2e.conftest import start
from e2e.conftest import wait_listening

pytestmark = [pytest.mark.e2e]

LEAVE_SCRIPT = Path (__file__).parent / "leave.py"

LEAVE_PORT = 8093

DELAY_MILLISECONDS = 2000
LONG_DELAY_MILLISECONDS = 30000

REQUEST_SECONDS = 4
POLL_SECONDS = 0.05
QUIET_SECONDS = 0.1

# the requests start to see that the cerver is leaving a bit after the signal
NOTICE_SECONDS = 0.5

# a stop without a wait, with a machine that is busy
STOP_AT_ONCE_SECONDS = 8

READY_PATH = "/ready"
PATHS = ("/api/plain", "/api/async")

SIGNALS = (signal.SIGTERM, signal.SIGINT)

def _signal (process, number: int) -> None:
	"""Sends a signal with no connection around it: with a thread for each connection, one that arrives with the signal
	takes the place of its interruption, and Python only calls its handler after cerver_start () returns."""
	time.sleep (QUIET_SECONDS)
	process.send_signal (number)
	time.sleep (QUIET_SECONDS)

def _status (path: str) -> int | None:
	"""Returns the status of a request, None when the port is closed."""
	connection = http.client.HTTPConnection (SERVER_ADDRESS, LEAVE_PORT, timeout=REQUEST_SECONDS)

	try:
		connection.request ("GET", path)
		status = connection.getresponse ().status

	except (OSError, http.client.HTTPException):
		status = None

	finally:
		connection.close ()

	return status

@pytest.fixture
def leaving ():
	processes = []

	def create (mode: str, milliseconds: int):
		process = start (["python3", "-u", str (LEAVE_SCRIPT), mode, str (LEAVE_PORT), str (milliseconds)])
		processes.append (process)

		assert wait_listening (process, LEAVE_PORT), output (process)

		# the async loop runs before the stop
		assert _status (READY_PATH) == 200
		assert [_status (path) for path in PATHS] == [200, 200]

		return process

	yield create

	for process in processes:
		if (process.poll () is None):
			process.kill ()

		process.wait ()

class TestLeave:

	@pytest.mark.parametrize ("number", SIGNALS, ids=lambda number: number.name)
	@pytest.mark.parametrize ("mode", ("run", "main"))
	def test_it_says_that_it_leaves_for_the_whole_delay (self, leaving, mode, number):
		process = leaving (mode, DELAY_MILLISECONDS)

		sent = time.monotonic () + QUIET_SECONDS
		_signal (process, number)

		seen = []
		while ((process.poll () is None) and (time.monotonic () - sent < STOP_SECONDS)):
			at = time.monotonic () - sent
			seen.append ((round (at, 2), _status (READY_PATH), *[_status (path) for path in PATHS]))
			time.sleep (POLL_SECONDS)

		seconds = time.monotonic () - sent

		assert process.poll () == 0, output (process)

		assert seconds >= DELAY_MILLISECONDS / 1000, f"it stopped after {seconds:.2f} s: {seen}\n{output (process)}"

		# the ones in the middle of the delay: it is not ready, and it still answers
		middle = [answers for at, *answers in seen if (NOTICE_SECONDS < at < DELAY_MILLISECONDS / 1000 - NOTICE_SECONDS)]
		assert middle and all (answers == [503, 200, 200] for answers in middle), f"{seen}\n{output (process)}"

	@pytest.mark.parametrize ("mode", ("run", "main"))
	def test_a_second_signal_ends_the_wait (self, leaving, mode):
		process = leaving (mode, LONG_DELAY_MILLISECONDS)

		_signal (process, signal.SIGTERM)

		limit = time.monotonic () + REQUEST_SECONDS
		while ((_status (READY_PATH) != 503) and (time.monotonic () < limit)):
			time.sleep (POLL_SECONDS)

		assert _status (READY_PATH) == 503, output (process)
		assert process.poll () is None, output (process)

		sent = time.monotonic ()
		_signal (process, signal.SIGTERM)

		assert process.wait (timeout=LONG_DELAY_MILLISECONDS / 1000) == 0, output (process)
		assert time.monotonic () - sent < STOP_AT_ONCE_SECONDS, output (process)

	def test_without_a_delay_it_stops_at_once_also_with_two_signals (self, leaving):
		process = leaving ("run", 0)

		sent = time.monotonic ()
		process.send_signal (signal.SIGTERM)
		process.send_signal (signal.SIGINT)

		assert process.wait (timeout=STOP_SECONDS) == 0, output (process)
		assert time.monotonic () - sent < STOP_AT_ONCE_SECONDS, output (process)
