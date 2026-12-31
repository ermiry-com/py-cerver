"""The functions of cerver that keep the GIL (keeps_gil of lib_function ()), in a process that stops while it works.

A function that keeps the GIL and waits for a mutex whose owner waits for the GIL stops the whole process: the requests
end without their responses, and the signal does nothing.

The status 0 of the process is also the one of its end: the responses in cycles that nobody collected before are released
by the interpreter when it ends, after the teardown of the cerver.
"""

import http.client
import pytest
import signal
import threading
import time
from pathlib import Path

from e2e.conftest import SERVER_ADDRESS
from e2e.conftest import STOP_SECONDS
from e2e.conftest import output
from e2e.conftest import start
from e2e.conftest import wait_listening

pytestmark = [pytest.mark.e2e]

GIL_SCRIPT = Path (__file__).parent / "gil.py"

GIL_PORT = 8094

CLIENTS = 4
WORK_SECONDS = 1
REQUEST_SECONDS = 16

ROUNDS = 3

def requests (answers: list, stopping: threading.Event, failures: list) -> None:
	"""Sends requests in one connection until the server closes it, that is only right when it stops."""
	connection = http.client.HTTPConnection (SERVER_ADDRESS, GIL_PORT, timeout=REQUEST_SECONDS)

	try:
		while (True):
			connection.request ("GET", "/api/data")
			response = connection.getresponse ()
			answers.append ((response.status, response.read ()))

	except TimeoutError as error:
		failures.append (error)

	except (OSError, http.client.HTTPException) as error:
		if (not stopping.is_set ()):
			failures.append (error)

	finally:
		connection.close ()

@pytest.mark.parametrize ("number", range (ROUNDS))
def test_it_answers_and_stops_with_responses_released_everywhere (number):
	process = start (["python3", "-u", "-X", "faulthandler", str (GIL_SCRIPT), str (GIL_PORT)])
	answers, failures, stopping = [], [], threading.Event ()

	try:
		assert wait_listening (process, GIL_PORT), output (process)

		clients = [threading.Thread (target=requests, args=(answers, stopping, failures)) for _ in range (CLIENTS)]
		for client in clients:
			client.start ()

		time.sleep (WORK_SECONDS)

		# the clients do not wait for it, the requests go on when the signal arrives
		stopping.set ()
		process.send_signal (signal.SIGTERM)

		assert process.wait (timeout=STOP_SECONDS) == 0, output (process)

		for client in clients:
			client.join ()

	finally:
		if (process.poll () is None):
			# where each thread was
			process.send_signal (signal.SIGABRT)
			process.wait ()

	assert not failures, output (process)
	assert len (answers) > CLIENTS
	assert set (answers) == {(200, b'{"status": "ok"}')}
