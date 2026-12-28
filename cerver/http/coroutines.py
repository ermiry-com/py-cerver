"""Handlers that are coroutines: one loop of asyncio for the process, and their requests wait without a thread."""

import asyncio
import atexit
import contextvars
import functools
import inspect
import itertools
import sys
import threading
import time
import traceback

from concurrent.futures import ThreadPoolExecutor
from json import dumps
from typing import Any, Callable

from ..callbacks import callback_keep
from ..core.run import cerver_run_starts, cerver_run_stops
from ..utils.log import cerver_log_error, cerver_log_traceback, cerver_log_warning

from .cerver.deferred import HTTP_DEFERRED_ABANDON_TIMEOUT, HTTP_DEFERRED_ABANDON_CLIENT, HTTP_DEFERRED_ABANDON_STOP
from .cerver.deferred import HttpDeferredAbandoned, HttpDeferredDelete
from .cerver.deferred import http_receive_defer_with, http_receive_complete
from .cerver.receive import HTTP_STAGE_RESPONSE, http_receive_get_stage
from .content import HTTP_CONTENT_TYPE_JSON
from .responses.core import http_response_add_content_length_header, http_response_add_content_type_header
from .responses.core import http_response_create, http_response_delete, http_response_send
from .status import HTTP_STATUS_INTERNAL_SERVER_ERROR, HTTP_STATUS_SERVICE_UNAVAILABLE

__all__ = [
	"HTTP_ASYNC_DEFAULT_MAX_REQUESTS", "HTTP_ASYNC_DEFAULT_THREADS",
	"HTTP_ASYNC_DEFAULT_STALL_SECONDS", "HTTP_ASYNC_DEFAULT_STOP_SECONDS",
	"HTTP_ASYNC_HANDLED", "HTTP_ASYNC_BUSY_ERROR", "HTTP_ASYNC_SERVER_ERROR",
	"HttpAsyncEnded", "HttpAsyncAbandoned", "HttpAsyncStopped", "HttpAsyncPointer", "HttpAsyncPending",
	"http_async_is_declared", "http_async_is_awaitable", "http_async_discard", "http_async_log_error", "http_async_pending",
	"HttpAsync", "http_async", "http_async_handler", "http_async_stop"
]

# the requests that wait for a coroutine at the same time, the next one is answered with 503
HTTP_ASYNC_DEFAULT_MAX_REQUESTS = 1 << 10

# the threads that encode, send and complete what the coroutines returned
HTTP_ASYNC_DEFAULT_THREADS = 4

# the seconds that the loop can take to run its next callback before a warning
HTTP_ASYNC_DEFAULT_STALL_SECONDS = 0.1

# the seconds that a stop waits for the coroutines before it cancels them
HTTP_ASYNC_DEFAULT_STOP_SECONDS = 5.0

# the seconds between two checks of the loop
HTTP_ASYNC_WATCH_SECONDS = 0.05

# the seconds that a coroutine has to end once nobody waits for its response, before a warning
HTTP_ASYNC_ABANDONED_SECONDS = 30.0

# the seconds that a stop waits for the coroutines that it cancelled, and for the functions of the shutdown
HTTP_ASYNC_CANCEL_SECONDS = 2.0

# the works that a request can ask for, like HTTP_AFTER_MAX_JOBS_BY_REQUEST
HTTP_ASYNC_MAX_AFTERS = 8

# the attribute of a handler whose decorator already takes care of the coroutine of its function
HTTP_ASYNC_HANDLED = "http_async_handled"

HTTP_ASYNC_BUSY_ERROR = {"error": "Service unavailable!"}
HTTP_ASYNC_SERVER_ERROR = {"error": "Internal error!"}

HTTP_ASYNC_LOOP_THREAD_NAME = "cerver-async"
HTTP_ASYNC_POOL_THREAD_NAME = "cerver-async-pool"
HTTP_ASYNC_WATCH_THREAD_NAME = "cerver-async-watch"

# a message of the log of cerver has up to 4096 bytes, and the end of a traceback is what says the error
HTTP_ASYNC_TRACEBACK_SIZE = 3584

HTTP_ASYNC_ABANDON_NAMES = {
	HTTP_DEFERRED_ABANDON_TIMEOUT: "its time ended",
	HTTP_DEFERRED_ABANDON_CLIENT: "its client left",
	HTTP_DEFERRED_ABANDON_STOP: "the cerver stops"
}

TEXT_ENCODING = "utf-8"

# a task that outlives its handler can ask for a work while its request ends
HTTP_ASYNC_AFTERS_LOCK = threading.Lock ()

class HttpAsyncEnded (RuntimeError):
	"""The receive or the request of an async handler was used after its request ended: their memory is of another one.

	A function of cerver raises it inside of a ctypes.ArgumentError, that has its name in its text.
	"""

class HttpAsyncAbandoned (Exception):
	"""Nobody waits for the response of an async handler anymore: cerver already answered or cut its client.

	Attributes:
		reason: An HTTP_DEFERRED_ABANDON_* value.
	"""

	def __init__ (self, reason: int):
		super ().__init__ (HTTP_ASYNC_ABANDON_NAMES.get (reason, reason))
		self.reason = reason

class HttpAsyncStopped (Exception):
	"""The coroutine of an async handler was cancelled by the stop of the loop; its client still waits, and gets a 503."""

class HttpAsyncPointer:
	"""The receive or the request that an async handler gets, that every function of cerver takes like its address.

	Once the request ended it raises HttpAsyncEnded, so a task that outlives its handler does not use the memory of
	another request. It is a help and not a lock: a task that uses it at the same time that its request ends is not
	stopped.
	"""

	__slots__ = ("address", "pending")

	def __init__ (self, address: int, pending: "HttpAsyncPending"):
		self.address = address
		self.pending = pending

	@property
	def _as_parameter_ (self) -> int:
		if (self.pending.ended):
			raise HttpAsyncEnded ("The request of this handler already ended")

		return self.address

	def __bool__ (self) -> bool:
		return bool (self.address)

	def __int__ (self) -> int:
		return self._as_parameter_

	def __index__ (self) -> int:
		return self._as_parameter_

	def __eq__ (self, other: Any) -> bool:
		return self.address == (other.address if (isinstance (other, HttpAsyncPointer)) else other)

	def __hash__ (self) -> int:
		return hash (self.address)

	def __repr__ (self) -> str:
		return f"HttpAsyncPointer ({self.address:#x})"

class HttpAsyncPending:
	"""A request that waits for its coroutine.

	Attributes:
		http_receive: The address of the HttpReceive.
		request: The address of the HttpRequest.
		receive_pointer: The HttpAsyncPointer of the receive, for the handler.
		request_pointer: The HttpAsyncPointer of the request, for the handler.
		abandoned: The HTTP_DEFERRED_ABANDON_* value once nobody waits for the response, None before.
		stopped: True when the stop of the loop cancelled its coroutine.
		ended: True once the request was completed.
		start: When its handler started, from time.monotonic ().
	"""

	__slots__ = (
		"key", "http_receive", "request", "receive_pointer", "request_pointer",
		"finish", "task", "loop", "context", "abandoned", "abandoned_at", "stopped", "deferred", "claimed", "ended",
		"afters", "asked", "start"
	)

	def __init__ (self, http_receive: int, request: int):
		self.key = 0
		self.http_receive = http_receive
		self.request = request
		self.receive_pointer = HttpAsyncPointer (http_receive, self)
		self.request_pointer = HttpAsyncPointer (request, self)
		self.finish: Callable | None = None
		self.task: asyncio.Task | None = None
		self.loop: asyncio.AbstractEventLoop | None = None
		self.context: contextvars.Context | None = None
		self.abandoned: int | None = None
		self.abandoned_at = 0.0
		self.stopped = False
		# cerver waits for its http_receive_complete (): before that its handler still has it
		self.deferred = False
		# the one that completes it took it: a request is completed once
		self.claimed = False
		self.ended = False
		self.afters: list = []
		# its works were already asked for, a later one is not taken
		self.asked = False
		self.start = time.monotonic ()

	def after_add (self, work: Callable [[], bool]) -> bool:
		"""Keeps a work that is asked for when the request ends, in the thread that has it by then.

		Args:
			work: Asks cerver for the work, returns if it was taken.

		Returns:
			False when the request already has HTTP_ASYNC_MAX_AFTERS, or its works were already asked for.
		"""
		with HTTP_ASYNC_AFTERS_LOCK:
			is_taken = (not self.asked) and (len (self.afters) < HTTP_ASYNC_MAX_AFTERS)
			if (is_taken):
				self.afters.append (work)

		return is_taken

	def after_ask (self) -> None:
		"""Asks cerver for the works that were kept, in the thread that has the request and before it ends."""
		with HTTP_ASYNC_AFTERS_LOCK:
			works, self.afters = self.afters, []
			self.asked = True

		for work in works:
			try:
				if (not work ()):
					cerver_log_error (b"A work after the response of an async handler was not taken")

			except BaseException as error:
				http_async_log_error (b"A work after the response of an async handler failed:", error)

	def end (self) -> None:
		"""Ends a request that was not deferred, in the thread of its handler."""
		self.after_ask ()
		self.ended = True

	def error (self, error: BaseException | None) -> BaseException | None:
		"""Returns the error of the coroutine: an HttpAsyncAbandoned when nobody waits for its response, and an
		HttpAsyncStopped for the one that the stop of the loop cancelled."""
		result = error
		is_cancelled = (error is None) or isinstance (error, asyncio.CancelledError)

		if (is_cancelled and (self.abandoned is not None)):
			result = HttpAsyncAbandoned (self.abandoned)

		elif (self.stopped and isinstance (error, asyncio.CancelledError)):
			result = HttpAsyncStopped ()

		return result

def http_async_is_declared (function: Any) -> bool:
	"""Returns if a function says that it returns a coroutine, through the decorators that keep its original."""
	original = inspect.unwrap (function) if (callable (function)) else function

	return inspect.iscoroutinefunction (original) or inspect.iscoroutinefunction (getattr (original, "__call__", None))

def http_async_is_awaitable (value: Any) -> bool:
	"""Returns if what a handler returned is awaited: a coroutine, a task or a future."""
	return hasattr (type (value), "__await__")

def http_async_log_error (message: bytes, error: BaseException) -> None:
	"""Writes an exception with its traceback to the log of cerver."""
	cerver_log_traceback (error, message)

def http_async_answer (http_receive: int, status: int, data: dict) -> None:
	"""Answers a request that will not run its coroutine, in the thread of its handler."""
	body = dumps (data).encode (TEXT_ENCODING)

	response = http_response_create (status, body, len (body))
	if (response):
		http_response_add_content_type_header (response, HTTP_CONTENT_TYPE_JSON)
		http_response_add_content_length_header (response, len (body))
		http_response_send (response, http_receive)
		http_response_delete (response)

def http_async_discard (awaitable: Any) -> None:
	"""Closes a coroutine that will never run, so Python does not warn about it."""
	close = getattr (awaitable, "close", None)
	if (close is not None):
		close ()

class HttpAsync:
	"""The loop of asyncio of the process, in its own thread, and the requests that wait for a coroutine.

	The loop only runs the coroutines. What they returned is encoded, sent and completed in a few threads, because
	a response waits for a slow client and what runs after it usually writes to a database: in the loop, any of them
	would stop every other request. Those threads run with a copy of the context of the coroutine (contextvars).

	It starts with the first request of an async handler, or with start (); a process without them has no more threads.
	Once it was stopped, the requests get 503 until start () is called again.

	Attributes:
		max_requests: The requests that wait at the same time, the next one is answered with 503.
		n_threads: The threads that complete the requests. Each response that waits for a slow client keeps one until
			the send timeout of the cerver.
		stall_seconds: How long the loop can take to run its next callback before a warning, 0 for no check.
	"""

	def __init__ (
		self, max_requests: int = HTTP_ASYNC_DEFAULT_MAX_REQUESTS, n_threads: int = HTTP_ASYNC_DEFAULT_THREADS,
		stall_seconds: float = HTTP_ASYNC_DEFAULT_STALL_SECONDS
	):
		self.max_requests = max_requests
		self.n_threads = n_threads
		self.stall_seconds = stall_seconds

		self.loop: asyncio.AbstractEventLoop | None = None
		self.thread: threading.Thread | None = None
		self.pool: ThreadPoolExecutor | None = None

		self.lock = threading.Lock ()
		self.changed = threading.Condition (self.lock)
		# one stop at a time
		self.stopping = threading.Lock ()
		self.ready = threading.Event ()
		self.beat = threading.Event ()

		self.keys = itertools.count (1)
		# by their key, until cerver says that its notice does not use it anymore
		self.noticed: dict = {}
		# by the address of their receive, until they are completed
		self.pendings: dict = {}
		# the requests that a thread of the pool is completing, or will
		self.finishing: set = set ()

		self.stop_seconds = HTTP_ASYNC_DEFAULT_STOP_SECONDS

		self.is_stopping = False
		self.is_closed = False
		# the loop that its stop already ended
		self.halted: asyncio.AbstractEventLoop | None = None
		self.n_stalls = 0
		self.n_ignored = 0

		self.startup: list = []
		self.shutdown: list = []

	def configure (
		self, max_requests: int | None = None, n_threads: int | None = None, stall_seconds: float | None = None,
		stop_seconds: float | None = None
	) -> None:
		"""Changes the limits, before the loop starts: later only the most requests and the time of the stop change.

		Args:
			max_requests: The requests that wait at the same time.
			n_threads: The threads that complete the requests.
			stall_seconds: How long the loop can take to run its next callback before a warning, 0 for no check.
			stop_seconds: How long the stop of cerver_run () waits for the coroutines before it cancels them,
				HTTP_ASYNC_DEFAULT_STOP_SECONDS by default. What stops the process, like Docker after 10 seconds, has to
				give more time than this one and the drain of the cerver together.
		"""
		if (stop_seconds is not None):
			self.stop_seconds = stop_seconds

		if (max_requests is not None):
			self.max_requests = max_requests

		if (n_threads is not None):
			self.n_threads = n_threads

		if (stall_seconds is not None):
			self.stall_seconds = stall_seconds

	def on_startup (self, function: Callable) -> Callable:
		"""Adds a function, async or not, that runs inside of the loop before its first coroutine: it opens the clients
		that the handlers await. It can be used as a decorator. A value of contextvars that it sets is not seen by the
		requests, that run with the context of the thread of their handler."""
		self.startup.append (function)
		return function

	def on_shutdown (self, function: Callable) -> Callable:
		"""Adds a function, async or not, that runs inside of the loop when it stops. It can be used as a decorator.

		It runs after the last request, unless a coroutine ignored its cancellation: that one can still be running."""
		self.shutdown.append (function)
		return function

	def count (self) -> int:
		"""Returns the requests that wait for a coroutine."""
		return len (self.pendings)

	def waiting (self) -> int:
		"""Returns the requests that cerver deferred and that were not completed; the ones that still wait for the
		startup of the loop are of their handlers."""
		with self.lock:
			return sum (1 for pending in self.pendings.values () if (pending.deferred))

	def start (self) -> None:
		"""Starts the loop and its threads, and waits for the functions of the startup; it opens a loop that was stopped.

		Raises:
			RuntimeError: If the threads could not start.
		"""
		# not in the middle of a stop
		with self.stopping:
			with self.lock:
				self.is_closed = False
				self.open ()

		self.ready.wait ()

	def open (self) -> bool:
		"""Starts the loop once, with the lock; False for a loop that was stopped and that nobody started again."""
		if ((self.loop is None) and (not self.is_closed)):
			self.is_stopping = False
			self.ready.clear ()

			loop = asyncio.new_event_loop ()
			pool = ThreadPoolExecutor (self.n_threads, thread_name_prefix=HTTP_ASYNC_POOL_THREAD_NAME)
			thread = threading.Thread (target=self.serve, args=(loop, ), name=HTTP_ASYNC_LOOP_THREAD_NAME, daemon=True)

			try:
				thread.start ()

			# nothing is left behind: the next request tries again
			except BaseException:
				self.ready.set ()
				pool.shutdown (wait=False)
				loop.close ()
				raise

			self.loop, self.thread, self.pool = loop, thread, pool

			# the loop works without the one that watches it
			try:
				threading.Thread (
					target=self.watch, args=(loop, thread), name=HTTP_ASYNC_WATCH_THREAD_NAME, daemon=True
				).start ()

			except BaseException as error:
				http_async_log_error (b"The loop of the async handlers runs without the thread that watches it:", error)

		return not self.is_closed

	def serve (self, loop: asyncio.AbstractEventLoop) -> None:
		"""Runs the loop in its thread until it is stopped."""
		asyncio.set_event_loop (loop)

		try:
			loop.run_until_complete (self.hooks (self.startup, b"A function of the startup of the async handlers failed:"))

		except BaseException as error:
			http_async_log_error (b"The startup of the async handlers did not end:", error)

		finally:
			self.ready.set ()

		# only when the stop already ended this loop, while its startup still ran: a startup that ends by itself during a
		# stop goes on, so the functions of the shutdown close what it opened
		is_running = self.halted is not loop
		while (is_running):
			try:
				loop.run_forever ()
				is_running = False

			# a SystemExit or a KeyboardInterrupt of a task leaves the loop: the other requests go on
			except BaseException as error:
				http_async_log_error (b"A task of an async handler stopped the loop, that runs again:", error)

	async def hooks (self, functions: list, message: bytes) -> None:
		"""Runs the functions of the startup or of the shutdown, the exception of one is logged and the next ones run."""
		for function in list (functions):
			try:
				result = function ()
				if (inspect.isawaitable (result)):
					await result

			except asyncio.CancelledError:
				raise

			except BaseException as error:
				http_async_log_error (message, error)

	def watch (self, loop: asyncio.AbstractEventLoop, thread: threading.Thread) -> None:
		"""Checks from another thread that the loop runs its callbacks in time, a call that blocks inside of a coroutine
		stops every other request; and counts the coroutines that do not end."""
		beat = threading.Event ()

		self.ready.wait ()

		while (thread.is_alive () and (not loop.is_closed ()) and (not self.is_stopping)):
			if (self.stall_seconds > 0):
				beat.clear ()
				sent = time.monotonic ()

				try:
					loop.call_soon_threadsafe (beat.set)

				except RuntimeError:
					break

				if (not beat.wait (self.stall_seconds)):
					self.stalled (loop, thread, beat, sent)

			self.late ()

			time.sleep (HTTP_ASYNC_WATCH_SECONDS)

	def stalled (
		self, loop: asyncio.AbstractEventLoop, thread: threading.Thread, beat: threading.Event, sent: float
	) -> None:
		"""Logs what the loop is running when it does not answer, once for each time that it stops."""
		frame = sys._current_frames ().get (thread.ident)
		stack = "".join (traceback.format_stack (frame)) if (frame is not None) else ""

		while ((not beat.wait (self.stall_seconds)) and thread.is_alive () and (not self.is_stopping)):
			pass

		if (beat.is_set ()):
			self.n_stalls += 1

			seconds = time.monotonic () - sent
			text = stack.encode (TEXT_ENCODING, "backslashreplace")[-HTTP_ASYNC_TRACEBACK_SIZE:]

			cerver_log_warning (
				f"The loop of the async handlers was blocked for {seconds:.3f} seconds, every request waited for:\n".encode (TEXT_ENCODING) + text
			)

	def late (self) -> None:
		"""Counts and logs the coroutines that did not end after nobody waited for their response."""
		limit = time.monotonic () - HTTP_ASYNC_ABANDONED_SECONDS

		with self.lock:
			late = [
				pending for pending in self.pendings.values ()
				if ((pending.abandoned is not None) and (0 < pending.abandoned_at < limit))
			]

			for pending in late:
				# once for each one
				pending.abandoned_at = 0.0

			self.n_ignored += len (late)

		if (late):
			cerver_log_warning (
				f"{len (late)} async handlers did not end {HTTP_ASYNC_ABANDONED_SECONDS:.0f} seconds after they were cancelled: "
				"their requests keep their memory until they do".encode (TEXT_ENCODING)
			)

	def take (self, pending: HttpAsyncPending, finish: Callable) -> tuple:
		"""Gives a request its place and the loop that runs it.

		Returns:
			The loop and the pool, both None over the limit or when the loop stops or was stopped.
		"""
		loop, pool = None, None

		with self.lock:
			if ((not self.is_stopping) and self.opened () and (len (self.pendings) < self.max_requests)):
				loop, pool = self.loop, self.pool

				pending.key = next (self.keys)
				pending.finish = finish
				pending.loop = loop

				self.noticed[pending.key] = pending
				self.pendings[pending.http_receive] = pending

		return loop, pool

	def opened (self) -> bool:
		"""Starts the loop once, with the lock; a loop whose thread can not start is one that does not take requests."""
		is_open = False

		try:
			is_open = self.open ()

		except BaseException as error:
			http_async_log_error (b"The loop of the async handlers could not start:", error)

		return is_open

	def release (self, pending: HttpAsyncPending) -> None:
		"""Returns the place of a request that ends."""
		with self.changed:
			self.pendings.pop (pending.http_receive, None)
			self.changed.notify_all ()

	def refuse (self, pending: HttpAsyncPending, awaitable: Any, status: int, data: dict) -> None:
		"""Answers a request whose coroutine will not run, in the thread of its handler."""
		http_async_discard (awaitable)
		http_async_answer (pending.http_receive, status, data)
		pending.end ()

	def defer (self, pending: HttpAsyncPending, awaitable: Any, finish: Callable) -> None:
		"""Defers a request and gives its coroutine to the loop, in the thread of its handler.

		A request without a place is answered with 503. One that can not be deferred, like a WebSocket or one whose body
		is read by pieces, is answered with 500 and ends with its handler.

		Args:
			pending: The request.
			awaitable: What its handler returned.
			finish: Called with (pending, value, error) in a thread of the pool, with what the coroutine returned or
				raised; it sends the response, and the request is completed when it returns.
		"""
		loop, pool = self.take (pending, finish)
		if (loop is None):
			self.refuse (pending, awaitable, HTTP_STATUS_SERVICE_UNAVAILABLE, HTTP_ASYNC_BUSY_ERROR)
			return

		self.ready.wait ()

		# a stop that came while the startup ran: the request is still of its handler, that answers it
		if (self.is_stopping):
			self.noticed.pop (pending.key, None)
			self.release (pending)

			self.refuse (pending, awaitable, HTTP_STATUS_SERVICE_UNAVAILABLE, HTTP_ASYNC_BUSY_ERROR)
			return

		if (http_receive_defer_with (pending.http_receive, HTTP_ASYNC_ABANDONED, pending.key, HTTP_ASYNC_DELETE)):
			self.noticed.pop (pending.key, None)
			self.release (pending)

			cerver_log_error (b"The request of an async handler can not be deferred: a WebSocket or a body that is read by pieces")
			self.refuse (pending, awaitable, HTTP_STATUS_INTERNAL_SERVER_ERROR, HTTP_ASYNC_SERVER_ERROR)
			return

		pending.deferred = True

		try:
			loop.call_soon_threadsafe (self.launch, pending, awaitable, pool)

		# the loop was closed: the request is deferred, and it is completed here
		except BaseException as error:
			http_async_discard (awaitable)
			self.finish (pending, None, error)

	def launch (self, pending: HttpAsyncPending, awaitable: Any, pool: ThreadPoolExecutor) -> None:
		"""Creates the task of a request, inside of the loop."""
		# the notice can come before the task exists, and a task that is cancelled before its first step never runs
		if ((pending.abandoned is not None) or self.is_stopping):
			pending.stopped = pending.abandoned is None

			http_async_discard (awaitable)
			self.deliver (pool, pending, None, asyncio.CancelledError ())

		else:
			pending.task = asyncio.get_running_loop ().create_task (self.run (pending, awaitable))
			pending.task.add_done_callback (functools.partial (self.done, pending, awaitable, pool))

	async def run (self, pending: HttpAsyncPending, awaitable: Any) -> tuple:
		"""Awaits what the handler returned.

		Returns:
			What it returned and None, or None and its exception; a cancellation is the one of its task.
		"""
		value, error = None, None

		try:
			value = await awaitable

		except asyncio.CancelledError:
			raise

		# also a SystemExit, that would end the loop
		except BaseException as exception:
			error = exception

		finally:
			# what runs after the coroutine sees its values
			pending.context = contextvars.copy_context ()

		return value, error

	def done (self, pending: HttpAsyncPending, awaitable: Any, pool: ThreadPoolExecutor, task: asyncio.Task) -> None:
		"""Takes the end of the task of a request, inside of the loop: a request ends when its task really does, not when
		it is cancelled, and also when it was cancelled before it started."""
		value, error = None, None

		if (task.cancelled ()):
			error = asyncio.CancelledError ()
			http_async_discard (awaitable)

		else:
			value, error = task.result ()

		self.deliver (pool, pending, value, error)

	def deliver (self, pool: ThreadPoolExecutor, pending: HttpAsyncPending, value: Any, error: BaseException | None) -> None:
		"""Gives the end of a request to the pool: nothing of the request runs in the loop, because to encode, to send
		and to complete wait for others. A pool that is gone completes it here."""
		context = pending.context or contextvars.copy_context ()

		with self.lock:
			self.finishing.add (pending)

		try:
			pool.submit (context.run, self.finish, pending, value, error)

		except BaseException:
			context.run (self.finish, pending, value, error)

	def finish (self, pending: HttpAsyncPending, value: Any, error: BaseException | None) -> bool:
		"""Answers and completes a request, once, in a thread of the pool; False when it was already completed."""
		# a pool that fails to start a thread keeps the work that it could not run, and a stop completes what is left
		with self.lock:
			is_claimed = pending.claimed
			pending.claimed = True

		if (is_claimed):
			return False

		try:
			pending.finish (pending, value, pending.error (error))

		except BaseException as failure:
			http_async_log_error (b"The response of an async handler failed:", failure)

		finally:
			pending.after_ask ()
			pending.ended = True

			# before the request is completed: the address of its receive can be the one of another request right after
			self.release (pending)

			http_receive_complete (pending.http_receive)

			# the stop waits until here; who came second for the same request finds nothing to take out
			with self.changed:
				self.finishing.discard (pending)
				self.changed.notify_all ()

		return True

	def abandon (self, reason: int, key: int | None) -> None:
		"""Takes the notice of cerver that nobody waits for a response, in one of its threads: it does not wait."""
		pending = self.noticed.get (key)
		# the one of the request: another loop can run by now
		loop = pending.loop if (pending is not None) else None

		if ((pending is not None) and (loop is not None)):
			pending.abandoned = reason
			pending.abandoned_at = time.monotonic ()

			try:
				loop.call_soon_threadsafe (self.cancel, pending)

			except RuntimeError:
				pass

	def halt (self, loop: asyncio.AbstractEventLoop) -> None:
		"""Ends a loop for its stop, inside of it."""
		self.halted = loop
		loop.stop ()

	def cancel (self, pending: HttpAsyncPending) -> None:
		"""Cancels the task of a request, inside of the loop."""
		if ((pending.task is not None) and (not pending.task.done ())):
			try:
				pending.task.cancel ()

			# the task of a loop that was closed
			except RuntimeError:
				pass

	def cancel_all (self) -> None:
		"""Cancels every task for the stop of the loop, inside of it."""
		with self.lock:
			pendings = list (self.pendings.values ())

		for pending in pendings:
			if (pending.abandoned is None):
				pending.stopped = True

			self.cancel (pending)

	def wait (self, seconds: float) -> bool:
		"""Waits until no request waits for a coroutine or is being completed, returns if it happened in time."""
		with self.changed:
			return self.changed.wait_for (lambda: (not self.pendings) and (not self.finishing), max (seconds, 0))

	def reopen (self) -> None:
		"""Lets a loop that was stopped start again with its next request: cerver_run () calls it for the cerver that it
		starts. Another cerver of the same process that is still alive calls start () by itself."""
		with self.stopping:
			with self.lock:
				self.is_closed = False

				# the stop ended: its loop is gone, and the next request starts another one
				if (self.loop is None):
					self.is_stopping = False

	def stop (self, seconds: float | None = None) -> int:
		"""Stops the loop before cerver_teardown (): the new requests get 503, the ones that wait have the seconds to end,
		then they are cancelled and answered with 503, the functions of the shutdown run and the loop ends.

		The requests get 503 until start () is called again: the ones that come while the cerver drains do not start
		another loop.

		Args:
			seconds: The time that the coroutines have before they are cancelled, the stop_seconds of configure () by
				default. The drain of the cerver starts after this call returns: their times add up.

		Returns:
			The requests whose coroutines did not end in time after their cancellation. They are completed here with a
			503 when the loop ended; with a loop that a coroutine still blocks they are not, and their cerver keeps its
			memory.

		Raises:
			RuntimeError: If a coroutine, a function of the loop or one that runs after a response calls it: it would
				wait for itself.
		"""
		name = threading.current_thread ().name
		if ((threading.current_thread () is self.thread) or name.startswith (HTTP_ASYNC_POOL_THREAD_NAME)):
			raise RuntimeError ("The loop of the async handlers can not be stopped from one of its threads")

		if (seconds is None):
			seconds = self.stop_seconds

		with self.stopping:
			with self.lock:
				loop, thread, pool = self.loop, self.thread, self.pool
				self.is_stopping = True
				self.is_closed = True

			remaining = 0
			if (loop is not None):
				try:
					remaining = self.end (loop, thread, pool, seconds)

				finally:
					with self.lock:
						self.loop, self.thread, self.pool = None, None, None

		if (remaining):
			left = self.waiting ()

			cerver_log_error ((
				f"{remaining} async handlers did not end in time after their cancellation: "
				f"{remaining - left} were answered with 503 by the stop, {left} were not completed"
			).encode (TEXT_ENCODING))

		return remaining

	def end (
		self, loop: asyncio.AbstractEventLoop, thread: threading.Thread, pool: ThreadPoolExecutor, seconds: float
	) -> int:
		"""Ends a loop for stop (), returns the requests that were not completed."""
		if (not self.wait (seconds)):
			loop.call_soon_threadsafe (self.cancel_all)
			self.wait (HTTP_ASYNC_CANCEL_SECONDS)

		remaining = self.waiting ()

		try:
			done = asyncio.run_coroutine_threadsafe (
				self.hooks (self.shutdown, b"A function of the shutdown of the async handlers failed:"), loop
			)

			try:
				done.result (HTTP_ASYNC_CANCEL_SECONDS)

			except BaseException as error:
				done.cancel ()
				http_async_log_error (b"The shutdown of the async handlers did not end:", error)

			loop.call_soon_threadsafe (self.halt, loop)

		except RuntimeError as error:
			http_async_log_error (b"The loop of the async handlers was already closed:", error)

		thread.join (HTTP_ASYNC_CANCEL_SECONDS)

		# the responses that are being sent had their time: the stop does not wait for one that never ends
		pool.shutdown (wait=False)

		if (not thread.is_alive ()):
			loop.close ()

			# no coroutine runs again, so nothing else uses these requests: they are completed here, and the teardown
			# of the cerver does not wait for them
			# the ones that were not deferred yet are still of their handlers
			with self.lock:
				pendings = [pending for pending in self.pendings.values () if (pending.deferred)]

			for pending in pendings:
				pending.stopped = pending.abandoned is None
				self.finish (pending, None, asyncio.CancelledError ())

		return remaining

	def close (self) -> None:
		"""Stops a loop that nobody waits for when the process ends."""
		if ((self.loop is not None) and (not self.pendings)):
			self.stop (0)

http_async = HttpAsync ()

def http_async_abandoned (reason: int, key: int | None) -> None:
	http_async.abandon (reason, key)

def http_async_delete (key: int | None) -> None:
	http_async.noticed.pop (key, None)

# cerver calls them from its threads, with the key of the request as their args
HTTP_ASYNC_ABANDONED = callback_keep (HttpDeferredAbandoned (http_async_abandoned))
HTTP_ASYNC_DELETE = callback_keep (HttpDeferredDelete (http_async_delete))

atexit.register (http_async.close)

# cerver_run () opens the loop for the cerver that it starts, and stops it before the teardown of that cerver
cerver_run_starts.append (http_async.reopen)
cerver_run_stops.append (http_async.stop)

def http_async_pending (http_receive: Any) -> HttpAsyncPending | None:
	"""Returns the request of an async handler that waits for its coroutine, from its receive.

	Args:
		http_receive: What the handler got, an HttpAsyncPointer or the address of the HttpReceive.

	Returns:
		The HttpAsyncPending, None for a request that does not wait for a coroutine.
	"""
	result = None
	if (isinstance (http_receive, HttpAsyncPointer)):
		result = http_receive.pending

	elif (isinstance (http_receive, int)):
		result = http_async.pendings.get (http_receive)

	return result

def http_async_finish (pending: HttpAsyncPending, value: Any, error: BaseException | None) -> None:
	"""Ends the request of an async handler that sends its own response: its exception is logged, and cerver
	answers 500 when nothing was sent."""
	if (isinstance (error, HttpAsyncStopped)):
		# its client still waits
		if (http_receive_get_stage (pending.http_receive) != HTTP_STAGE_RESPONSE):
			http_async_answer (pending.http_receive, HTTP_STATUS_SERVICE_UNAVAILABLE, HTTP_ASYNC_BUSY_ERROR)

	elif ((error is not None) and (not isinstance (error, HttpAsyncAbandoned))):
		http_async_log_error (b"An async handler failed:", error)

def http_async_handler (function: Callable) -> Callable:
	"""Returns the handler of a function that says that it is async and sends its own response.

	Args:
		function: An async function (http_receive, request).

	Returns:
		The function (http_receive, request) that defers the request and gives its coroutine to the loop.
	"""
	def handler (http_receive: int, request: int) -> None:
		pending = HttpAsyncPending (http_receive, request)

		try:
			value = function (pending.receive_pointer, pending.request_pointer)

		except BaseException as error:
			pending.end ()
			http_async_log_error (b"An async handler failed:", error)
			return

		if (http_async_is_awaitable (value)):
			http_async.defer (pending, value, http_async_finish)

		else:
			pending.end ()

	handler.__name__ = getattr (function, "__name__", "handler")
	handler.__doc__ = getattr (function, "__doc__", None)

	return handler

def http_async_stop (seconds: float | None = None) -> int:
	"""Stops the loop of the async handlers, before cerver_teardown () (HttpAsync.stop ()); cerver_run () does it.

	Args:
		seconds: The time that the coroutines have before they are cancelled, the stop_seconds of
			http_async.configure () by default.

	Returns:
		The requests whose coroutines did not end in time after their cancellation.
	"""
	return http_async.stop (seconds)
