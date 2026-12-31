"""More requests than the service can handle, and a stop that a balancer sees before its port is closed.

A request that waited too long for a thread is answered with 503 instead of late, a handler gives to what it asks only
the time that its request has left, and the metrics have a thread of their own. After a SIGTERM the ready route answers
503 for two seconds, while the service still answers everything else; a second one stops it at once.

	python3 examples/protection/overload.py
	curl http://localhost:8080/api/reports
	for i in $(seq 16); do curl -s -o /dev/null -w "%{http_code}\\n" http://localhost:8080/api/reports & done; wait
	curl -i http://localhost:8080/api/reports/async     # 503, what it awaits takes more than its time
	curl -i http://localhost:8080/ready                 # 200, and 503 after kill -TERM <pid>
"""

import asyncio
import os
import sys
import time

from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_run
from cerver import cerver_set_stop_delay
from cerver.http import HTTP_STATUS_SERVICE_UNAVAILABLE
from cerver.http import HttpError
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_queue_timeout
from cerver.http import http_cerver_set_ready_route
from cerver.http import http_group
from cerver.http import http_in_time
from cerver.http import http_json
from cerver.http import http_receive_time_left

SERVICE_NAME = "overload"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))
SERVICE_THREADS = 2

# how long the service still answers after it is asked to stop: more than what its balancer takes to see it
STOP_DELAY_MILLISECONDS = 2000

# a request that waited for a thread more than this is answered with 503, and its handler does not run
QUEUE_TIMEOUT_MILLISECONDS = 500

# the time of a report, from the last byte of its request until its response starts
REPORT_TIMEOUT_MILLISECONDS = 3000
ASYNC_TIMEOUT_MILLISECONDS = 500

# what a report takes, in seconds
REPORT_SECONDS = 1

NO_TIME = {"error": "No time left for the report!"}

def register (http_cerver: int) -> None:
	reports = http_group (http_cerver, "api/reports")

	@reports.get ("/", timeout=REPORT_TIMEOUT_MILLISECONDS)
	@http_json
	def report (http_receive, request):
		"""GET /api/reports, what it waited for its thread is already gone"""
		left = http_receive_time_left (http_receive)
		if (left < REPORT_SECONDS):
			raise HttpError (HTTP_STATUS_SERVICE_UNAVAILABLE, NO_TIME)

		# in a service, the timeout of a query or of a call to another service
		time.sleep (min (left, REPORT_SECONDS))

		return {"left": left}

	@reports.get ("/async", timeout=ASYNC_TIMEOUT_MILLISECONDS)
	@http_json
	async def report_async (http_receive, request):
		"""GET /api/reports/async, what it awaits is cancelled when its time ends, and it is answered with 503"""
		await http_in_time (http_receive, asyncio.sleep (REPORT_SECONDS))

		return {"done": True}

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT, n_threads=SERVICE_THREADS)
	cerver_set_stop_delay (service, STOP_DELAY_MILLISECONDS)

	http_cerver = http_cerver_get (service)
	http_cerver_set_ready_route (http_cerver, b"/ready")
	http_cerver_set_queue_timeout (http_cerver, QUEUE_TIMEOUT_MILLISECONDS)

	register (http_cerver)

	# it returns two seconds after the first signal, once the requests ended
	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
