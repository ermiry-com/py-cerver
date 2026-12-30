"""Works after the response: what a request leaves to be done once its client has its answer."""

import functools
import itertools

from ctypes import CFUNCTYPE
from ctypes import c_void_p, c_uint, c_uint8
from typing import Any, Callable, TypeAlias

from ..callbacks import callback_keep
from ..lib import lib_function
from ..utils.log import cerver_log_traceback

from .coroutines import http_async_pending

__all__ = [
	"HTTP_AFTER_DEFAULT_THREADS", "HTTP_AFTER_DEFAULT_MAX_JOBS",
	"HTTP_AFTER_MAX_JOBS", "HTTP_AFTER_MAX_JOBS_BY_REQUEST",
	"HttpAfterWork", "HttpAfterDelete",
	"http_receive_after", "http_cerver_set_after_pool",
	"http_after_works", "http_after_ask", "http_after"
]

# the threads that run the works, when http_cerver_set_after_pool () does not say another number
HTTP_AFTER_DEFAULT_THREADS = 2

# the works that can wait at the same time, when http_cerver_set_after_pool () does not say another number
HTTP_AFTER_DEFAULT_MAX_JOBS = 1024

# the most works that can wait at the same time
HTTP_AFTER_MAX_JOBS = 1 << 20

# the works that a request can ask for
HTTP_AFTER_MAX_JOBS_BY_REQUEST = 8

# void (*) (void *), a work that runs after the response of a request
HttpAfterWork: TypeAlias = CFUNCTYPE (None, c_void_p) # type: ignore

# void (*) (void *), releases the data of a work
HttpAfterDelete: TypeAlias = CFUNCTYPE (None, c_void_p) # type: ignore

http_receive_after = lib_function (
	"http_receive_after", [c_void_p, c_void_p, c_void_p, c_void_p], c_uint8,
	"""Asks for a work that runs once the request ended, without making its client wait; http_after () takes a function
	of Python.

	Args:
		http_receive: The HttpReceive, in the thread that has the request.
		work: An HttpAfterWork kept by the caller.
		delete_data: An HttpAfterDelete kept by the caller, called exactly once after a 0, or None.
		data: An address or a number for the work, never something of the request.

	Returns:
		0 when the work was taken, 1 when it was not and the data is still of the caller.
	"""
)

http_cerver_set_after_pool = lib_function (
	"http_cerver_set_after_pool", [c_void_p, c_uint, c_uint], None,
	"""Sets the pool of the works that run after the responses, whose threads start with the cerver: one that can not
	start them does not start. Without this call they start with the first work.

	Args:
		http_cerver: The HttpCerver, before it starts.
		n_threads: The threads, 0 for HTTP_AFTER_DEFAULT_THREADS.
		max_jobs: The works that can wait at the same time, 0 for HTTP_AFTER_DEFAULT_MAX_JOBS.
	"""
)

# the works that cerver has not released, by their key
http_after_works: dict = {}

http_after_keys = itertools.count (1)

def http_after_work (key: int | None) -> None:
	work = http_after_works.get (key)
	if (work is not None):
		function, arguments, named = work

		try:
			function (*arguments, **named)

		except BaseException as error:
			cerver_log_traceback (error, b"A work after a response failed:")

def http_after_delete (key: int | None) -> None:
	http_after_works.pop (key, None)

# cerver calls them from the threads of its pool, with the key of the work as their data
HTTP_AFTER_WORK = callback_keep (HttpAfterWork (http_after_work))
HTTP_AFTER_DELETE = callback_keep (HttpAfterDelete (http_after_delete))

def http_after_ask (http_receive: int, function: Callable, arguments: tuple, named: dict) -> bool:
	"""Asks cerver for a work, in the thread that has the request.

	Returns:
		True when the work was taken: its arguments are kept until it ran, or until a stop discarded it.
	"""
	key = next (http_after_keys)
	http_after_works[key] = (function, arguments, named)

	is_taken = not http_receive_after (http_receive, HTTP_AFTER_WORK, HTTP_AFTER_DELETE, key)
	if (not is_taken):
		http_after_works.pop (key, None)

	return is_taken

def http_after (http_receive: Any, function: Callable, *arguments: Any, **named: Any) -> bool:
	"""Asks for a function that runs once the request ended, without making its client wait.

	Example:
		@api.post ("/")
		@http_json
		def item_create (http_receive, request):
			item = save (request)
			http_after (http_receive, notify, item["id"])
			return item

	It runs in a thread of cerver that only runs these works, also when the response was an error or the client left.
	The request does not exist by then: the function gets its own arguments, never the receive or the request. Its
	exception is logged.

	It is not a durable queue: a work is lost when the process ends without a teardown. What can not be lost goes to a
	queue outside of the process before the response.

	Args:
		http_receive: What the handler got.
		function: The function.
		*arguments: Its arguments, kept until it ran.
		**named: Its named arguments.

	Returns:
		True when the work was taken. False with HTTP_AFTER_MAX_JOBS_BY_REQUEST works in the request, a full pool, a
		WebSocket or a cerver that stopped. In an async handler it is asked for when its request is completed, and a
		pool that is full by then is only logged.
	"""
	pending = http_async_pending (http_receive)
	if (pending is not None):
		return pending.after_add (functools.partial (http_after_ask, pending.http_receive, function, arguments, named))

	return http_after_ask (http_receive, function, arguments, named)
