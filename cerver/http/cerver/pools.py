"""The named pools of threads of an HTTP cerver, and its health and ready routes."""

from ctypes import c_void_p, c_uint, c_uint32, c_size_t, c_bool, c_char_p
from typing import TypeAlias

from ...lib import LIB_SIZE_MAX, LIB_U32_MAX
from ...lib import lib_function, lib_c_string, lib_unsigned_check

from ...core.policies import CerverOverloadPolicy

__all__ = [
	"HTTP_CERVER_POOLS_SIZE", "HTTP_POOL_DEFAULT_NAME", "HTTP_POOL_ADMIN_NAME",
	"HttpPool",
	"http_cerver_pool_create", "http_cerver_pool_get_with_name", "http_pool_get_name",
	"http_pool_set_queue_size", "http_pool_set_overload_policy", "http_pool_set_wait_timeout",
	"http_pool_set_queue_timeout", "http_cerver_set_queue_timeout", "http_pool_set_max_parked",
	"http_cerver_set_health_route", "http_cerver_set_ready_route", "http_cerver_is_ready",
	"http_cerver_pool"
]

# the pools of threads that an HTTP cerver has at most, with the default one
HTTP_CERVER_POOLS_SIZE = 1 << 4

# the pool of the requests that did not choose one: the thpool of the cerver
HTTP_POOL_DEFAULT_NAME = b"default"

# the pool of the admin routes and the metrics, that cerver creates with one thread when it starts with event loops: they
# are answered when the other threads are busy. A pool that the service creates with this name is used for them
HTTP_POOL_ADMIN_NAME = b"admin"

HttpPool: TypeAlias = c_void_p # type: ignore

http_cerver_pool_create = lib_function (
	"http_cerver_pool_create", [c_void_p, c_char_p, c_uint], c_void_p,
	"""Creates a pool of threads in an HTTP cerver, before the cerver starts; its threads start with the cerver.

	The requests of the endpoints that chose the pool (http_group_set_pool (), http_endpoint_set_pool (),
	http_route_set_pool ()) are handled by its threads, so the handlers that take long do not keep the threads
	that the fast ones need. Only a cerver with CERVER_HANDLER_TYPE_EVENTS starts its named pools: with
	another handler type a warning is logged and every request is handled like before.

	Args:
		http_cerver: The HttpCerver.
		name: The name that the endpoints use to choose it, as bytes: a token of up to 31 bytes that no
			other pool of the cerver has ("default" is the one of the thpool of the cerver).
		n_threads: The threads of the pool, more than 0.

	Returns:
		The HttpPool, None for a name that is not valid or that another pool has, no threads, a cerver that
		already started or one that has HTTP_CERVER_POOLS_SIZE pools.
	"""
)

http_cerver_pool_get_with_name = lib_function (
	"http_cerver_pool_get_with_name", [c_void_p, c_char_p], c_void_p,
	"""Returns the pool of an HTTP cerver with a name.

	Args:
		http_cerver: The HttpCerver.
		name: The name as bytes, HTTP_POOL_DEFAULT_NAME for the default pool.

	Returns:
		The HttpPool, None when no pool has the name.
	"""
)

http_pool_get_name = lib_function (
	"http_pool_get_name", [c_void_p], c_char_p,
	"""Returns the name of a pool.

	Args:
		pool: The HttpPool.

	Returns:
		The name as bytes, None for a NULL pool.
	"""
)

http_pool_set_queue_size = lib_function (
	"http_pool_set_queue_size", [c_void_p, c_uint], None,
	"""Sets the jobs that can wait in the queue of a pool for one of its threads.

	The default pool takes its size from the cerver (cerver_set_thpool_queue_size ()).

	Args:
		pool: The HttpPool.
		queue_size: The size, rounded up to a power of 2; 0 uses the default of the thpool.
	"""
)

http_pool_set_overload_policy = lib_function (
	"http_pool_set_overload_policy", [c_void_p, CerverOverloadPolicy], None,
	"""Sets what a pool does with a request when its queue is full.

	CERVER_OVERLOAD_POLICY_WAIT keeps the request in its event loop until a place is free or its wait ends
	(http_pool_set_wait_timeout ()), then it is answered with 503; CERVER_OVERLOAD_POLICY_REJECT answers it
	with 503 at once. Without this call a pool uses the policy of its cerver.

	Args:
		pool: The HttpPool.
		policy: A CERVER_OVERLOAD_POLICY_* value.
	"""
)

http_pool_set_wait_timeout = lib_function (
	"http_pool_set_wait_timeout", [c_void_p, c_uint], None,
	"""Sets the seconds that a request waits for a place in a pool that is full, then it is answered with 503.

	Without this call a pool uses the wait of its cerver (cerver_set_overload_wait_timeout ()).

	Args:
		pool: The HttpPool.
		seconds: The seconds, with 0 a request does not wait; one of HTTP/2 that waits for its turn in its connection
			still has CERVER_DEFAULT_OVERLOAD_WAIT_TIMEOUT (cerver 2.1b-32).
	"""
)

http_pool_set_queue_timeout = lib_function (
	"http_pool_set_queue_timeout", [c_void_p, c_uint32], None,
	"""Sets the milliseconds that a request can wait for a thread of a pool, from its last byte: one that waited more is
	answered with 503 (with Retry-After) when a thread takes it, and its handler does not run.

	A cerver with more requests than it can handle answers in time the ones that it can, instead of all of them late.
	The time has what the request waited in its event loop for a place in the queue. A request with a time of its own
	(http_endpoint_set_timeout ()) has the shortest one of both. Without this call a pool uses the time of its cerver
	(http_cerver_set_queue_timeout ()).

	It is checked when a thread takes the request: while every thread of the pool is busy, no request is answered.
	Only with CERVER_HANDLER_TYPE_EVENTS.

	Args:
		pool: The HttpPool.
		milliseconds: The milliseconds, 0 for no time.
	"""
)

http_cerver_set_queue_timeout = lib_function (
	"http_cerver_set_queue_timeout", [c_void_p, c_uint32], None,
	"""Sets the milliseconds that a request can wait for a thread in the pools that did not set their own, like
	http_pool_set_queue_timeout ().

	Args:
		http_cerver: The HttpCerver.
		milliseconds: The milliseconds, 0 (the default) for no time.
	"""
)

http_pool_set_max_parked = lib_function (
	"http_pool_set_max_parked", [c_void_p, c_size_t], None,
	"""Sets the requests that can wait in their event loops for a place in the queue of a pool, with
	CERVER_OVERLOAD_POLICY_WAIT: with that many waiting, the next one is answered with 503 at once.

	Args:
		pool: The HttpPool.
		max_parked: The requests, 0 (the default) for no limit.
	"""
)

http_cerver_set_health_route = lib_function (
	"http_cerver_set_health_route", [c_void_p, c_char_p], None,
	"""Sets the path of the health route of an HTTP cerver: a GET or a HEAD of it is answered with 200 while
	the cerver runs.

	With CERVER_HANDLER_TYPE_EVENTS it is answered by the event loop, also when every thread is busy; with
	another handler type it waits for a thread like any request. It has no authentication and it is not
	counted in the stats of the routes.

	Args:
		http_cerver: The HttpCerver.
		path: The complete path as bytes, like b"/api/health"; None removes the route.
	"""
)

http_cerver_set_ready_route = lib_function (
	"http_cerver_set_ready_route", [c_void_p, c_char_p], None,
	"""Sets the path of the ready route of an HTTP cerver: 200 when the cerver can take a request, and 503
	with Retry-After when one of its pools has no place for a request or has requests that wait for one,
	or when the cerver is stopping.

	Args:
		http_cerver: The HttpCerver.
		path: The complete path as bytes, like b"/api/ready"; None removes the route.
	"""
)

http_cerver_is_ready = lib_function (
	"http_cerver_is_ready", [c_void_p], c_bool,
	"""Returns whether an HTTP cerver can take a request: what its ready route answers.

	Args:
		http_cerver: The HttpCerver.

	Returns:
		False for a cerver that has not started or that is stopping, or one with a pool that has no place for a request or that has
		requests that wait for one.
	"""
)

def http_cerver_pool (
	http_cerver: int, name: str | bytes, n_threads: int,
	queue_size: int | None = None, overload_policy: int | None = None, wait_timeout: int | None = None,
	queue_timeout: int | None = None, max_parked: int | None = None
) -> int | None:
	"""Creates a pool of threads in an HTTP cerver with its settings.

	Args:
		http_cerver: The HttpCerver.
		name: The name of the pool.
		n_threads: The threads of the pool.
		queue_size: The jobs that can wait in its queue, None for the default of the thpool.
		overload_policy: A CERVER_OVERLOAD_POLICY_* value, None for the policy of the cerver.
		wait_timeout: The seconds that a request waits for a place, None for the wait of the cerver.
		queue_timeout: The milliseconds that a request can wait for one of its threads, None for the ones of the cerver.
		max_parked: The requests that can wait for a place in its queue, None for no limit.

	Returns:
		The HttpPool, None when it could not be created.

	Raises:
		ValueError: The queue timeout or the most requests that wait are out of their range.
	"""
	# before there is a pool: C keeps only the last bits of a number that does not fit
	if (queue_timeout is not None):
		lib_unsigned_check (queue_timeout, LIB_U32_MAX, "queue timeout")

	if (max_parked is not None):
		lib_unsigned_check (max_parked, LIB_SIZE_MAX, "limit of the requests that wait")

	pool = http_cerver_pool_create (http_cerver, lib_c_string (name), n_threads)
	if (pool):
		if (queue_size is not None):
			http_pool_set_queue_size (pool, queue_size)

		if (overload_policy is not None):
			http_pool_set_overload_policy (pool, overload_policy)

		if (wait_timeout is not None):
			http_pool_set_wait_timeout (pool, wait_timeout)

		if (queue_timeout is not None):
			http_pool_set_queue_timeout (pool, queue_timeout)

		if (max_parked is not None):
			http_pool_set_max_parked (pool, max_parked)

	return pool
