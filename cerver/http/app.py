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
