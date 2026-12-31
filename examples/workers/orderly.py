"""A service with background workers that stops in order, without losing the work that it accepted:

	1. After the first signal the ready route answers 503 and the service still answers the rest: the balancer has two
		seconds to see it.
	2. The port is closed and the requests that were being answered end, cerver_run () does it.
	3. Nobody can add work anymore, so the workers have some seconds to end the queue.
	4. The jobs that run then are waited for, and the ones that did not start are written in the log.

	python3 examples/workers/orderly.py
	for i in 1 2 3 4 5 6; do curl -X POST http://localhost:8080/api/reports -d '{"name": "monthly"}'; done
	kill -TERM <pid>
	curl -i http://localhost:8080/ready             # 503
	curl http://localhost:8080/api/reports          # still answered

What stops the process waits for all of it, like the stop_grace_period of a compose: here 2 seconds of delay, the drain
of the requests, 8 seconds of the queue and one job more. The queue is in the memory of the process: a kill -9 loses it.
Work that can not be lost is written in a database or in a queue of its own before it is answered with 202.
"""

import os
import sys
import threading
import time
import uuid

from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_run
from cerver import cerver_set_stop_delay
from cerver.http import HTTP_STATUS_ACCEPTED
from cerver.http import HTTP_STATUS_BAD_REQUEST
from cerver.http import HttpResult
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_queue_timeout
from cerver.http import http_cerver_set_ready_route
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_request_get_body_json
from cerver.http import validate_body_string
from cerver.threads import WorkerManager
from cerver.utils import cerver_log_success
from cerver.utils import cerver_log_warning

SERVICE_NAME = "orderly"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

STOP_DELAY_MILLISECONDS = 2000
QUEUE_TIMEOUT_MILLISECONDS = 1000

# what the queue has to end after the last request
DRAIN_SECONDS = float (os.environ.get ("DRAIN_SECONDS", 8))

WORKERS = 2

# what a report takes, in seconds
REPORT_SECONDS = 0.5

class Reports:
	"""The reports that were accepted, and the workers that build them."""

	def __init__ (self):
		# the ones that did not end, by their id
		self.pending = {}
		self.done = 0

		self.changed = threading.Condition ()
		self.workers = WorkerManager ("reports", self.build, min_workers=WORKERS, max_workers=WORKERS)

	def start (self) -> int:
		return self.workers.start ()

	def add (self, name: str) -> dict:
		report = {"id": uuid.uuid4 ().hex, "name": name}

		with self.changed:
			self.pending[report["id"]] = report

		if (self.workers.push (report)):
			with self.changed:
				del self.pending[report["id"]]

			raise RuntimeError ("The report was not added to the queue")

		return report

	def build (self, report: dict) -> None:
		"""Runs in a thread of a worker."""
		try:
			time.sleep (REPORT_SECONDS)
			cerver_log_success (f"Report {report['id']} is done")

		finally:
			with self.changed:
				self.pending.pop (report["id"])
				self.done += 1
				self.changed.notify_all ()

	def stats (self) -> dict:
		with self.changed:
			return {"done": self.done, "pending": len (self.pending)}

	def stop (self, seconds: float) -> list:
		"""Ends the workers, after the service has no more requests.

		Args:
			seconds: What the queue has to end.

		Returns:
			The reports that did not start.
		"""
		with self.changed:
			self.changed.wait_for (lambda: not self.pending, seconds)

		# each worker ends the job that it has, and it does not take another one
		self.workers.end ()
		self.workers.delete ()

		return list (self.pending.values ())

def register (http_cerver: int, reports: Reports) -> None:
	api = http_group (http_cerver, "api/reports")

	@api.post ("/")
	@http_json
	def report_create (http_receive, request):
		"""POST /api/reports"""
		errors = {}
		name = validate_body_string (http_request_get_body_json (request) or {}, "name", errors)
		if (errors):
			return HttpResult ({"errors": errors}, HTTP_STATUS_BAD_REQUEST)

		return HttpResult ({"id": reports.add (name)["id"]}, HTTP_STATUS_ACCEPTED)

	@api.get ("/")
	@http_json
	def report_stats (http_receive, request):
		"""GET /api/reports"""
		return reports.stats ()

def main () -> int:
	cerver_init ()

	reports = Reports ()
	if (reports.start ()):
		sys.exit ("The workers did not start")

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)
	cerver_set_stop_delay (service, STOP_DELAY_MILLISECONDS)

	http_cerver = http_cerver_get (service)
	http_cerver_set_ready_route (http_cerver, b"/ready")
	http_cerver_set_queue_timeout (http_cerver, QUEUE_TIMEOUT_MILLISECONDS)

	register (http_cerver, reports)

	# it returns after the delay and the drain: no handler runs anymore, so nobody adds a report
	result = cerver_run (service)

	for report in reports.stop (DRAIN_SECONDS):
		cerver_log_warning (f"Report {report['id']} did not start")

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
