"""Runs a cerver from the main thread of Python until SIGINT or SIGTERM."""

import signal
import threading
from queue import Empty
from queue import SimpleQueue

from ..utils.log import cerver_log_error

from .cerver import cerver_start, cerver_shutdown, cerver_teardown

__all__ = [
	"CERVER_RUN_STOP_SIGNALS", "CERVER_RUN_POLL_SECONDS",
	"cerver_run_starts", "cerver_run_stops", "cerver_run"
]

CERVER_RUN_STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM)

# how often the waiting thread checks that cerver_start () is still running
CERVER_RUN_POLL_SECONDS = 1

# what cerver_run () calls after the cerver stopped to accept and before its teardown, like the stop of the loop of
# the async handlers
cerver_run_stops: list = []

# what cerver_run () calls before it starts its cerver, like what opens again the loop of the async handlers
cerver_run_starts: list = []

def cerver_run_start (cerver: int, result: list, stops: SimpleQueue) -> None:
	"""Runs cerver_start (), keeps its result and wakes up who waits for a signal."""
	result.append (cerver_start (cerver))
	stops.put (None)

def cerver_run_wait (stops: SimpleQueue, thread: threading.Thread) -> None:
	"""Waits for a stop signal, or for cerver_start () to return by itself (it failed to start)."""
	while (thread.is_alive ()):
		try:
			stops.get (timeout=CERVER_RUN_POLL_SECONDS)
			break

		except Empty:
			pass

def cerver_run_leave (cerver: int, stops: SimpleQueue, thread: threading.Thread, result: list) -> int:
	"""Waits for cerver_start () to return after a request to stop. Another signal asks for the stop again: it ends the
	wait of a cerver with a stop delay (cerver_set_stop_delay ()), and in one without it does nothing."""
	errors = 0

	while (thread.is_alive () and (not result)):
		try:
			# None is the end of cerver_start ()
			if (stops.get (timeout=CERVER_RUN_POLL_SECONDS) is not None):
				errors |= cerver_shutdown (cerver)

		except Empty:
			pass

	thread.join ()

	return errors

def cerver_run (cerver: int) -> int:
	"""Starts the cerver in a thread and waits in the calling thread for SIGINT or SIGTERM.

	With cerver_start () in the main thread, Python calls the handlers of the application once the cerver stopped. Here
	they are not called: Python handles the signal in the calling thread and stops the cerver with cerver_shutdown (),
	that also cancels a start that has not happened yet, and then cerver_teardown ().

	With a stop delay (cerver_set_stop_delay ()) the cerver still answers after the first signal, also its async handlers,
	and a second signal ends that wait. What stops the process has to give it the delay, the stop_seconds of http_async
	and the drain together.

	It must be called from the main thread (signal.signal ()), and the previous handlers are
	restored before it returns. The caller releases the rest after it (cerver_end ()).

	Args:
		cerver: The cerver to run.

	Returns:
		0 when the cerver started, stopped and was released without errors.
	"""
	# its put () can interrupt its get (): the lock of an Event that is waited hangs the handler of a signal
	stops = SimpleQueue ()
	previous = {
		number: signal.signal (number, lambda signum, frame: stops.put (signum))
		for number in CERVER_RUN_STOP_SIGNALS
	}

	for start in list (cerver_run_starts):
		start ()

	result = []
	thread = threading.Thread (target=cerver_run_start, args=(cerver, result, stops), daemon=True)
	thread.start ()

	cerver_run_wait (stops, thread)

	shutdown = cerver_shutdown (cerver)
	shutdown |= cerver_run_leave (cerver, stops, thread, result)

	# the exception of one does not skip the teardown
	for stop in list (cerver_run_stops):
		try:
			stop ()

		except BaseException as error:
			cerver_log_error (f"A stop of cerver_run () failed: {error!r}".encode ("utf-8", "backslashreplace"))

	teardown = cerver_teardown (cerver)

	# None is a handler that was not installed from python, it can not be restored
	for number, handler in previous.items ():
		if (handler is not None):
			signal.signal (number, handler)

	return result[0] | shutdown | teardown
