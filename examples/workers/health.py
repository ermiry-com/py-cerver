"""A worker without HTTP that tells Docker if its loop moves on, until SIGINT or SIGTERM.

	PORT=8081 python3 examples/workers/health.py
	curl -i http://127.0.0.1:8081/health

The health check of its Dockerfile, for an image of Python without curl (urlopen () raises with a 503):

	HEALTHCHECK CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen ('http://127.0.0.1:8081/health', timeout=4)"]
"""

import os
import queue
import signal
import sys
import threading
import time

from cerver import cerver_init, cerver_end
from cerver.threads import WorkerHealth
from cerver.utils import cerver_log_error, cerver_log_success

HEALTH_PORT = int (os.environ.get ("PORT", 8081))

# the loop beats at least once in each wait for an event, so the wait is shorter than the idle timeout
EVENT_WAIT_SECONDS = 1
IDLE_TIMEOUT = 16

# the longest that an event takes
JOB_TIMEOUT = 64
JOB_SECONDS = 0.1

EXAMPLE_EVENTS = 8

stopped = threading.Event ()

events = queue.Queue ()

def event_handle (event: dict) -> None:
	time.sleep (JOB_SECONDS)
	cerver_log_success (f"Handled event {event['index']} of type {event['type']}")

def stop (signum, frame) -> None:
	stopped.set ()

def loop (health: WorkerHealth) -> None:
	"""Handles the events until the worker is stopped."""
	while (not stopped.is_set ()):
		health.beat ()

		try:
			event = events.get (timeout=EVENT_WAIT_SECONDS)
			with health.job (event["type"]):
				event_handle (event)

		except queue.Empty:
			pass

		except Exception as error:
			cerver_log_error (f"An event failed: {error}")

def main () -> int:
	cerver_init ()

	signal.signal (signal.SIGINT, stop)
	signal.signal (signal.SIGTERM, stop)

	for index in range (EXAMPLE_EVENTS):
		events.put ({"index": index, "type": "example"})

	health = WorkerHealth (HEALTH_PORT, IDLE_TIMEOUT, JOB_TIMEOUT)
	health.start ()

	loop (health)

	health.stop ()

	cerver_end ()

	return 0

if __name__ == "__main__":
	sys.exit (main ())
