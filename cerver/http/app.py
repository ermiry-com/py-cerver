"""A web application: a cerver, its routes, and the threads of Python that handle their requests."""

import atexit
import signal
from contextlib import suppress
from queue import Empty
from queue import SimpleQueue
from threading import Event
from threading import Lock
from threading import RLock
from threading import Thread
from threading import current_thread
from threading import main_thread
from time import monotonic
from time import sleep
from typing import Any
from typing import Iterable

from ..lib import lib
from ..lib import lib_c_string

from ..native import Queue

from . import bindings
from .errors import HttpAppError
from .routes import METHODS
from .routes import HttpGroup
from .routes import path_join
from .worker import worker_run

__all__ = ["HttpApp"]

POOL_NAME = b"python"

CONNECTION_QUEUE = 1024

DEFAULT_THREADS = 8
DEFAULT_QUEUE_SIZE = 1024
DEFAULT_QUEUE_TIMEOUT = 32
DEFAULT_DRAIN_TIMEOUT = 32

# the seconds between the checks of an application that runs
CHECK_SECONDS = 0.5

# what the threads have to end after their cerver did
JOIN_SECONDS = 5

# the wait for a thread that exists and did not reach its first instruction
START_SECONDS = 0.001

library_lock = Lock ()
library_state = {"started": False}

# the applications that started and were not released: a thread can still use what they have
live_applications: list = []

def library_end () -> None:
	"""Ends the library when the process does, if no thread can still use it."""
	if (not live_applications):
		bindings.cerver_end ()

def library_start () -> None:
	"""Starts the library, the first time that an application needs it."""
	with library_lock:
		if (not library_state["started"]):
			bindings.cerver_init ()
			atexit.register (library_end)

			library_state["started"] = True

class AppThread (Thread):
	"""A thread that can be ended also when an exception cut its start."""

	abandoned = False

	def run (self) -> None:
		"""Runs its method, if nobody ended the thread before it."""
		if (not self.abandoned):
			super ().run ()

	def end (self, timeout: float | None = None) -> None:
		"""Waits for the thread. One that did not start yet does not run its method anymore.

		Args:
			timeout: The seconds to wait, None for no limit.
		"""
		self.abandoned = True

		while (self.ident is not None):
			try:
				self.join (timeout)
				break

			# it has its id, and it did not tell that it started
			except RuntimeError:
				sleep (START_SECONDS)

class HttpApp (HttpGroup):
	"""A web application, it is also the group of its routes without a prefix.

	Each request is handled by one thread of Python, from its authentication to its response. The threads take the
	requests with their body already received; the ones that find every place of the queue taken, or that wait more
	than its timeout, are answered with 503 by cerver.
	"""

	def __init__ (
		self, port: int = 8080, threads: int = DEFAULT_THREADS, *,
		name: str = "web", host: str | None = None, loops: int = 0, auth: Any = None,
		max_body_size: int | None = None, request_timeout: int | None = None, send_timeout: int | None = None,
		queue_size: int = DEFAULT_QUEUE_SIZE, queue_timeout: int = DEFAULT_QUEUE_TIMEOUT,
		drain_timeout: int = DEFAULT_DRAIN_TIMEOUT,
		http2: bool = False, request_id: bool = False, trusted_proxies: Iterable[str] = (),
		health: str | None = None, ready: str | None = None
	) -> None:
		"""Creates an application, that takes requests when it runs.

		Args:
			port: The port where it listens.
			threads: The requests that are handled at the same time.
			name: The name of the cerver in its log.
			host: The address where it listens, every one of IPv4 without it.
			loops: The event loops of the cerver, one for each processor with 0. With more than one, another process
				of the same user can listen in the same port, and they share its connections.
			auth: The authentication of all the routes, see route ().
			max_body_size: The most bytes of a body, the 512 MB of cerver without it.
			request_timeout: The seconds that a request can last, the default of cerver without it.
			send_timeout: The seconds that a thread waits for a client that does not read its response, the default of
				cerver without it.
			queue_size: The requests that can wait for a thread.
			queue_timeout: The seconds that they wait, only the ones of request_timeout with 0.
			drain_timeout: The seconds that a stop waits for the requests, 0 for no limit.
			http2: Whether it also serves HTTP/2.
			request_id: Whether every request has an id, its X-Request-Id or a new one, that the response also has.
			trusted_proxies: The addresses or the networks of the proxies that tell the client_ip of a request, like
				"10.0.0.0/8". Without them it is the address of who connected.
			health: The path where cerver answers while it is alive, without a thread of Python.
			ready: The path where cerver tells whether it takes requests.

		Raises:
			HttpAppError: If a value is not valid.
		"""
		if ((threads < 1) or (queue_size < 1) or (not 0 < port < 65536)):
			raise HttpAppError ("an application needs a port, threads and places in its queue")

		numbers = (loops, max_body_size, request_timeout, send_timeout, queue_timeout, drain_timeout)
		if (any ((number is not None) and (number < 0) for number in numbers)):
			raise HttpAppError ("the settings of an application can not be negative")

		super ().__init__ ("", None, auth)

		self.port = port
		self.threads = threads
		self.name = name
		self.host = host
		self.loops = loops
		self.max_body_size = max_body_size
		self.request_timeout = request_timeout
		self.send_timeout = send_timeout
		self.queue_size = queue_size
		self.queue_timeout = queue_timeout
		self.drain_timeout = drain_timeout
		self.http2 = http2
		self.request_id = request_id
		self.trusted_proxies = (trusted_proxies,) if (isinstance (trusted_proxies, str)) else tuple (trusted_proxies)
		self.health = path_join ("", health) if (health is not None) else None
		self.ready = path_join ("", ready) if (ready is not None) else None

		self.cerver: int | None = None
		self.pool: int | None = None
		self.queue: Queue | None = None
		self.starter: Thread | None = None
		self.start_failed = False
		self.abandoned = False
		self.started = Event ()
		self.started_method = bindings.EventMethod (self.handle_started)
		self.workers: list = []

		self.retained: list = []

		# a signal asks for the stop in any instruction of the main thread: the lock of an Event could be of itself
		self.stopping = False
		self.wakes: SimpleQueue = SimpleQueue ()

		# one thread starts it or stops it at a time, the same one can ask for the stop inside of it
		self.lifecycle = RLock ()
		self.owner: Thread | None = None
		self.left = False

	def run (self) -> None:
		"""Runs the application until a SIGINT, a SIGTERM or shutdown (), and then waits for its requests.

		Out of the main thread of the process the signals are the business of who calls.

		Raises:
			HttpAppError: If it could not start, or a thread did not end.
		"""
		handlers = {}
		try:
			if (current_thread () is main_thread ()):
				for number in (signal.SIGINT, signal.SIGTERM):
					handlers[number] = signal.getsignal (number)
					signal.signal (number, self.handle_signal)

			self.start ()

			while ((not self.stopping) and (self.starter.is_alive ())):
				with suppress (Empty):
					self.wakes.get (timeout=CHECK_SECONDS)

			self.stop ()

		finally:
			for number, handler in handlers.items ():
				# None is a handler that Python did not install, and that it can not put back
				if (handler is not None):
					signal.signal (number, handler)

		self.check_started ()

	def handle_signal (self, number: int, frame: Any) -> None:
		"""Asks for the stop, the thread of run () does it."""
		self.shutdown ()

	def shutdown (self) -> None:
		"""Asks run () to stop, from any thread and also from a handler. It does not wait."""
		self.stopping = True
		self.wakes.put (None)

	def start (self) -> None:
		"""Starts the application and returns when it takes connections; stop () ends it.

		One that was already asked to stop does not stay started, and it is not an error.

		Raises:
			HttpAppError: If it already started once, or it could not: the log of cerver tells why.
		"""
		with self.lifecycle:
			self.check_open ()
			self.frozen = True
			self.owner = current_thread ()

			library_start ()
			live_applications.append (self)

			try:
				self.create ()
				self.start_threads ()
				self.started.wait ()

			except BaseException:
				self.finish ()
				raise

			finally:
				self.owner = None

			if ((self.start_failed) or (self.stopping)):
				self.finish ()

		self.check_started ()

	def check_started (self) -> None:
		"""Raises an HttpAppError when the cerver failed, also after it told that it started."""
		if (self.start_failed):
			raise HttpAppError (f"cerver could not start in the port {self.port}, its log has the reason")

	def start_threads (self) -> None:
		"""Starts the threads of the requests, and the one of the cerver. Each one is kept before it exists."""
		for index in range (self.threads):
			worker = AppThread (
				target=worker_run, args=(self.queue, self.routes, self.retained),
				name=f"{self.name}-{index}", daemon=True
			)
			self.workers.append (worker)
			worker.start ()

		self.starter = AppThread (target=self.serve, name=f"{self.name}-cerver", daemon=True)
		self.starter.start ()

	def serve (self) -> None:
		"""The thread of the cerver. The signals of the process are for the main thread, not for the ones of cerver."""
		signal.pthread_sigmask (signal.SIG_BLOCK, signal.valid_signals ())

		if (not self.abandoned):
			self.start_failed = bool (bindings.cerver_start (self.cerver))

		self.started.set ()

	def handle_started (self, data: int) -> None:
		"""The event of a cerver that already listens, it runs in the thread of the cerver."""
		bindings.cerver_event_data_delete (data)
		self.started.set ()

	def create (self) -> None:
		"""Creates the cerver with its settings, its queue and its routes."""
		self.cerver = bindings.cerver_create_web (lib_c_string (self.name), self.port, CONNECTION_QUEUE)
		if (not self.cerver):
			raise HttpAppError ("the cerver could not be created")

		bindings.cerver_set_reusable_address_flags (self.cerver, True)
		bindings.cerver_set_drain_timeout (self.cerver, self.drain_timeout)

		if (self.loops):
			bindings.cerver_set_io_threads (self.cerver, self.loops)

		if ((self.host is not None) and (bindings.cerver_set_bind_address (self.cerver, lib_c_string (self.host)))):
			raise HttpAppError (f"the address is not valid: {self.host}")

		if (bindings.cerver_event_register (
			self.cerver, bindings.EVENT_STARTED, self.started_method, None, None, False, True
		)):
			raise HttpAppError ("the start of the cerver could not be followed")

		http = bindings.cerver_http_get (self.cerver)

		if (self.max_body_size is not None):
			bindings.cerver_http_set_max_body_size (http, self.max_body_size)

		if (self.send_timeout is not None):
			bindings.cerver_set_send_timeout (self.cerver, self.send_timeout)

		if (self.request_timeout is not None):
			bindings.cerver_http_set_request_timeout (http, self.request_timeout)

		# without them cerver answers with 200 what does not have a route
		bindings.cerver_http_set_not_found_handler (http)
		bindings.cerver_http_set_method_not_allowed (http, True)

		bindings.cerver_http_set_request_id (http, self.request_id)

		if (self.trusted_proxies):
			bindings.cerver_http_set_trusted_proxies (http, bindings.TRUSTED_PROXIES_LIST)

		for network in self.trusted_proxies:
			if (bindings.cerver_http_add_trusted_proxy (http, lib_c_string (network))):
				raise HttpAppError (f"the trusted proxy is not valid, or there are more than 32: {network}")

		if ((self.http2) and (bindings.cerver_http_set_http2 (http, True))):
			raise HttpAppError ("HTTP/2 could not be enabled")

		if (self.health is not None):
			bindings.cerver_http_set_health_route (http, lib_c_string (self.health))

		if (self.ready is not None):
			bindings.cerver_http_set_ready_route (http, lib_c_string (self.ready))

		self.create_queue (http)
		self.create_routes (http)

	def create_queue (self, http: int) -> None:
		"""Creates the pool where the requests wait for the threads of the application."""
		self.pool = bindings.cerver_http_pool_create_external (http, POOL_NAME)
		if (not self.pool):
			raise HttpAppError ("the pool of the application could not be created")

		bindings.cerver_http_pool_set_queue_size (self.pool, self.queue_size)
		bindings.cerver_http_pool_set_queue_timeout (self.pool, self.queue_timeout)

		self.queue = Queue (self.pool)

	def create_routes (self, http: int) -> None:
		"""Adds the routes to the cerver, each one with its index."""
		handler = lib.cerver_http_pool_take_handler
		root = bindings.cerver_http_group_create (http, b"/")

		for index, route in enumerate (self.routes):
			route.compile ()

			method = METHODS[route.method]
			path = route.path.strip ("/")
			if (path):
				endpoint = bindings.cerver_http_group_route_add (root, method, lib_c_string (path), handler)

			else:
				endpoint = bindings.cerver_http_group_root_add (root, method, handler)

			if (not endpoint):
				raise HttpAppError (f"cerver did not accept the route {route.method} {route.path}")

			bindings.cerver_http_endpoint_set_custom_data (endpoint, self.queue.route (index), None)
			bindings.cerver_http_endpoint_set_pool (endpoint, POOL_NAME)

	def stop (self) -> None:
		"""Stops the application that start () started: waits for its requests, for its threads, and releases it.

		With more than one at the same time, each one returns when the application was released. The handler of a signal
		that calls it inside of a start () or of another stop () of its thread does not wait: that one ends it.

		Raises:
			HttpAppError: If it is called by a handler, that uses shutdown (), or if a request did not end.
		"""
		if (current_thread () in self.workers):
			raise HttpAppError ("a handler can not wait for its own end, it stops the application with shutdown ()")

		self.shutdown ()

		if (self.owner is not current_thread ()):
			with self.lifecycle:
				self.owner = current_thread ()
				try:
					self.finish ()

				finally:
					self.owner = None

	def finish (self) -> None:
		"""Ends what the application has, each part once: it can be called again when an exception cut it.

		Raises:
			HttpAppError: If a request did not end, its memory is not released.
		"""
		if (self.cerver):
			# a cerver that is starting is not stopped until it started, and one that did not begin does not do it
			self.abandoned = True
			if ((self.starter) and (self.starter.ident is not None)):
				self.started.wait ()

			bindings.cerver_shutdown (self.cerver)
			if (self.starter):
				self.starter.end ()

			# the threads still work: they take the requests that wait
			cerver, self.cerver = self.cerver, None
			bindings.cerver_teardown (cerver)

			# the cerver does not release what a request still uses, also when that one ends later
			self.left = bool ((self.queue) and (self.queue.active))

		if (self.pool):
			until = monotonic () + JOIN_SECONDS
			for worker in self.workers:
				worker.end (max (0, until - monotonic ()))

			ended = not any (worker.is_alive () for worker in self.workers)

			# a cerver that was not drained keeps its pool
			if ((ended) and (not self.left)):
				# an exception can hide its result, and what was released must not be released again
				self.left = True
				self.left = bool (bindings.cerver_http_pool_delete_external (self.pool))

			if ((self.left) or (not ended)):
				raise HttpAppError ("a request did not end in the time of the stop, its memory is not released")

		self.pool = None
		self.queue = None

		if (self in live_applications):
			live_applications.remove (self)
