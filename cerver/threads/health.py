"""The health of a worker: if its loop moves on, answered through HTTP for the health check of its container."""

import contextlib
import http.server
import json
import socketserver
import threading
import time

from typing import Any, Iterator

__all__ = [
	"WORKER_HEALTH_ADDRESS", "WORKER_HEALTH_PATH",
	"WORKER_HEALTH_IDLE_TIMEOUT", "WORKER_HEALTH_JOB_TIMEOUT",
	"WorkerHealth"
]

# only the container of the worker reaches it
WORKER_HEALTH_ADDRESS = "127.0.0.1"
WORKER_HEALTH_PATH = "/health"

# the seconds without a beat of a healthy worker, without a job and with one
WORKER_HEALTH_IDLE_TIMEOUT = 60
WORKER_HEALTH_JOB_TIMEOUT = 600

# how long a client that does not send its request is waited for, in seconds
WORKER_HEALTH_REQUEST_SECONDS = 4

WORKER_HEALTH_POLL_SECONDS = 0.1

WORKER_HEALTH_STATUS_OK = 200
WORKER_HEALTH_STATUS_NOT_FOUND = 404
WORKER_HEALTH_STATUS_UNAVAILABLE = 503

TEXT_ENCODING = "utf-8"

class WorkerHealthHandler (http.server.BaseHTTPRequestHandler):
	"""Answers a request with the state of the worker of its server."""

	timeout = WORKER_HEALTH_REQUEST_SECONDS

	def do_GET (self) -> None:
		"""Answers 200 when the worker is healthy and 503 when it is not."""
		status, state = WORKER_HEALTH_STATUS_NOT_FOUND, {"error": "Not found!"}

		if (self.path == WORKER_HEALTH_PATH):
			is_healthy, state = self.server.health.state ()
			status = WORKER_HEALTH_STATUS_OK if (is_healthy) else WORKER_HEALTH_STATUS_UNAVAILABLE

		body = json.dumps (state).encode (TEXT_ENCODING)

		self.send_response (status)
		self.send_header ("Content-Type", "application/json")
		self.send_header ("Content-Length", str (len (body)))
		self.end_headers ()

		if (self.command != "HEAD"):
			self.wfile.write (body)

	do_HEAD = do_GET

	def log_message (self, *arguments: Any) -> None:
		"""Writes nothing: the checks would fill the log of the worker."""

class WorkerHealthServer (socketserver.ThreadingMixIn, socketserver.TCPServer):
	"""The server of a WorkerHealth.

	It is not an http.server.HTTPServer, that asks the DNS for its own name when it binds. Each request has its thread,
	so a client that sends nothing does not delay the others.
	"""

	allow_reuse_address = True
	daemon_threads = True
	block_on_close = False

	def __init__ (self, address: tuple, health: "WorkerHealth"):
		self.health = health
		super ().__init__ (address, WorkerHealthHandler)

	def handle_error (self, request: Any, client_address: Any) -> None:
		"""Writes nothing: the client left before its response."""

class WorkerHealth:
	"""Tells if the loop of a worker moves on, with an HTTP server of its own thread.

	Example:
		health = WorkerHealth (port=8081, idle_timeout=60, job_timeout=600)
		health.start ()

		while (running):
			health.beat ()

			# it waits less than idle_timeout
			job = queue_get ()
			if (job):
				with health.job (job["type"]):
					job_handle (job)

	GET /health answers 200, or 503 when the last beat is older than the timeout: idle_timeout while the worker waits for
	jobs, and job_timeout while it has one, as a busy worker can not beat. A long job can call beat () between its parts.

	It watches a single loop: with two, the one that works would hide the stuck one, so each one has its own WorkerHealth.
	It never restarts anything, Docker only marks the container as unhealthy.

	Attributes:
		port: The port where it listens.
		current_job: The name of the job in progress, for the log of the worker; it is not answered.
	"""

	def __init__ (
		self, port: int,
		idle_timeout: float = WORKER_HEALTH_IDLE_TIMEOUT, job_timeout: float = WORKER_HEALTH_JOB_TIMEOUT,
		address: str = WORKER_HEALTH_ADDRESS
	):
		"""Prepares the health of a worker, it is answered after start ().

		Args:
			port: The port, 0 for any free one.
			idle_timeout: The seconds without a beat of a healthy worker that waits for jobs.
			job_timeout: The seconds that a job can take without a beat.
			address: The IPv4 address where it listens, only the one of the container by default.
		"""
		self.port = port
		self.address = address
		self.idle_timeout = idle_timeout
		self.job_timeout = job_timeout

		self.lock = threading.Lock ()
		self.last_beat = time.monotonic ()

		# the names of the jobs in progress, one can have others inside
		self.active = []
		self.current_job = None
		self.n_jobs = 0
		self.n_failed = 0

		self.server = None
		self.thread = None

	def start (self) -> None:
		"""Starts to answer.

		Raises:
			OSError: If the port is taken.
		"""
		self.server = WorkerHealthServer ((self.address, self.port), self)
		self.port = self.server.server_address[1]

		self.beat ()

		self.thread = threading.Thread (
			target=self.server.serve_forever, args=(WORKER_HEALTH_POLL_SECONDS,), daemon=True
		)
		self.thread.start ()

	def stop (self) -> None:
		"""Stops to answer and releases the port, it does nothing if it was not started."""
		if (self.server is not None):
			self.server.shutdown ()
			self.thread.join ()
			self.server.server_close ()

			self.server = None

	def beat (self) -> None:
		"""Tells that the loop of the worker moves on."""
		with self.lock:
			self.last_beat = time.monotonic ()

	def job_start (self, name: str | None) -> None:
		"""Adds a job in progress, it is also a beat."""
		with self.lock:
			self.active.append (name)
			self.current_job = name
			self.last_beat = time.monotonic ()

	def job_end (self, name: str | None, failed: bool) -> None:
		"""Counts a job that ended, it is also a beat: its time does not count for the wait after it."""
		with self.lock:
			self.active.remove (name)
			self.current_job = self.active[-1] if (self.active) else None
			self.last_beat = time.monotonic ()

			self.n_jobs += 1
			self.n_failed += failed

	@contextlib.contextmanager
	def job (self, name: str | None = None) -> Iterator [None]:
		"""Returns the context of a job, one that raises is counted as failed and its exception goes on.

		A job can have others inside, the worker is busy until the first one ends.

		Args:
			name: The name of the job, kept in current_job while it runs.
		"""
		self.job_start (name)

		failed = True
		try:
			yield
			failed = False

		finally:
			self.job_end (name, failed)

	def state (self) -> tuple:
		"""Returns if the worker is healthy, and the values that are answered."""
		with self.lock:
			silence = time.monotonic () - self.last_beat
			limit = self.job_timeout if (self.active) else self.idle_timeout

			return silence <= limit, {
				"status": "busy" if (self.active) else "idle",
				"seconds": round (silence, 1), "limit": limit,
				"jobs": self.n_jobs, "failed": self.n_failed
			}
