"""Groups of routes with decorators, and the callbacks of the handlers and the middlewares."""

import inspect

from typing import Any, Callable

from ..callbacks import callbacks, callback_failed, callback_keep, callback_wrap
from ..core.cerver import cerver_releases
from ..lib import LIB_U32_MAX
from ..lib import lib_c_string, lib_unsigned_check

from .cache import HttpCacheRoute, http_cache_check
from .cerver.server import http_cerver_get
from .coroutines import HTTP_ASYNC_HANDLED
from .coroutines import http_async, http_async_handler, http_async_is_declared
from .middleware import HTTP_MIDDLEWARE_RESULT_STOP, http_middleware_result
from .middleware import HttpBeforeMiddleware, HttpAfterMiddleware
from .http2.priority import HTTP2_PRIORITY_DEFAULT_URGENCY
from .http2.priority import HTTP2_PRIORITY_URGENCIES
from .requests.methods import REQUEST_METHOD_GET, REQUEST_METHOD_HEAD, REQUEST_METHOD_POST
from .requests.methods import REQUEST_METHOD_PUT, REQUEST_METHOD_PATCH, REQUEST_METHOD_DELETE
from .requests.methods import REQUEST_METHOD_OPTIONS
from .responses.json import http_response_json_send
from .results import HTTP_JSON_SERVER_ERROR, http_json_is_responded
from .routes import HTTP_ROUTE_MODIFIER_WEB_SOCKET, HttpHandler
from .status import HTTP_STATUS_INTERNAL_SERVER_ERROR
from .tree import http_cerver_group_create, http_group_create, http_group_route_add
from .tree import http_group_root_add
from .tree import http_group_add_before, http_group_add_after
from .tree import http_group_set_pool
from .tree import http_group_set_timeout, http_group_set_timeout_answer
from .tree import http_group_set_listener
from .tree import http_endpoint_set_modifier, http_endpoint_set_auth
from .tree import http_endpoint_set_max_body_size, http_endpoint_set_cors
from .tree import http_endpoint_set_body_streaming
from .tree import http_endpoint_set_etag, http_endpoint_set_compression
from .tree import http_endpoint_set_pool
from .tree import http_endpoint_set_timeout, http_endpoint_set_timeout_answer
from .tree import http_endpoint_set_priority
from .tree import http_endpoint_set_authentication_with_body
from .tree import http_endpoint_set_limiter
from .tree import http_endpoint_add_before, http_endpoint_add_after

__all__ = [
	"http_callbacks", "http_callback_keep", "http_callback_wrap",
	"http_handler", "http_async_is_plain", "http_async_is_certain", "http_async_check", "http_before_middleware", "http_after_middleware",
	"http_urgency_check", "http_endpoint_configure", "http_group_root_check",
	"HttpGroupRoute", "http_groups", "http_groups_remember", "http_groups_forget", "http_groups_release",
	"http_group_function_check",
	"HttpGroup", "http_group"
]

# the path of the endpoint of a group itself
HTTP_GROUP_ROOT_PATH = ""

PATH_SEPARATOR = "/"

# the top level groups that were created with their cerver, by its HttpCerver
http_groups = {}

# the kept callbacks, shared with the rest of the package (cerver.callbacks)
http_callbacks = callbacks
http_callback_keep = callback_keep
http_callback_wrap = callback_wrap

def http_handler (function: Callable) -> HttpHandler:
	"""Returns a function as a kept HttpHandler.

	A function that says that it is async, and that is not already the handler of another decorator like http_json,
	defers its request and runs as a coroutine in the loop of the process (HttpAsync); it sends its own response
	before it returns. Any other function is kept as it is.

	Args:
		function: A Python function (http_receive, request), or an HttpHandler.

	Returns:
		The HttpHandler, kept for as long as the process lives.
	"""
	if (isinstance (function, HttpHandler)):
		return callback_wrap (function, HttpHandler)

	is_signed = getattr (function, "http_signed", False)
	if (http_async_is_plain (function)):
		function = http_async_handler (function)

	handler = callback_wrap (function, HttpHandler)

	# a route with a cache asks for it, and the function is not seen anymore
	handler.http_signed = is_signed

	return handler

def http_async_is_plain (function: Callable) -> bool:
	"""Returns if a function is async without a decorator that already takes care of its coroutine."""
	return http_async_is_declared (function) and (not getattr (function, HTTP_ASYNC_HANDLED, False))

def http_async_is_certain (function: Any) -> bool:
	"""Returns if a function is async without a doubt: itself, or the function that the decorator of the JSON got."""
	result = inspect.iscoroutinefunction (function)

	if ((not result) and getattr (function, HTTP_ASYNC_HANDLED, False)):
		result = inspect.iscoroutinefunction (getattr (function, "__wrapped__", None))

	return result

def http_async_check (function: Callable, settings: dict) -> None:
	"""Checks that an async function can be the handler of an endpoint with these settings.

	Only a function that is async itself, or the one that http_json got, is refused: a normal function that keeps the
	name of an async one (functools.wraps) can await it by its own means. An async function below more decorators is
	not seen here, and its request is answered with 500 when it can not be deferred.

	Raises:
		TypeError: If it is a WebSocket or it reads its body by pieces, whose requests can not be deferred.
	"""
	if (http_async_is_certain (function)):
		if (settings.get ("modifier") == HTTP_ROUTE_MODIFIER_WEB_SOCKET):
			raise TypeError ("The handler of a WebSocket can not be async")

		if (settings.get ("body_streaming")):
			raise TypeError ("A handler that reads its body by pieces can not be async")

def http_before_middleware (function: Callable) -> HttpBeforeMiddleware:
	"""Returns a function as a kept HttpBeforeMiddleware.

	A function that raises, or that returns something that is not a number, answers a 500 and its handler does not run.
	Neither does it when the function already sent a response, with any result; one that rejects still returns
	HTTP_MIDDLEWARE_RESULT_STOP, because a response to a client that is gone does not count as sent.

	Args:
		function: A Python function (http_receive, request) that returns an HTTP_MIDDLEWARE_RESULT_*, None continues.

	Returns:
		The HttpBeforeMiddleware.
	"""
	def middleware (http_receive: int, request: int) -> int:
		try:
			result = http_middleware_result (function (http_receive, request))

			# who answered and did not say it: the request has its response
			if (http_json_is_responded (http_receive)):
				result = HTTP_MIDDLEWARE_RESULT_STOP

		except BaseException as error:
			callback_failed (error)
			result = HTTP_MIDDLEWARE_RESULT_STOP

			# if this fails too, the callback stops the request and cerver answers it
			if (not http_json_is_responded (http_receive)):
				http_response_json_send (http_receive, HTTP_STATUS_INTERNAL_SERVER_ERROR, HTTP_JSON_SERVER_ERROR)

		return result

	# a callback that is already one is kept as it is
	return callback_wrap (function if (isinstance (function, HttpBeforeMiddleware)) else middleware, HttpBeforeMiddleware)

def http_after_middleware (function: Callable) -> HttpAfterMiddleware:
	"""Returns a function as a kept HttpAfterMiddleware.

	Args:
		function: A Python function (http_receive, request).

	Returns:
		The HttpAfterMiddleware.
	"""
	return callback_wrap (function, HttpAfterMiddleware)

def http_urgency_check (urgency: int | None) -> int:
	"""Checks the urgency of a priority, because cerver does not set one that is out of its range.

	Args:
		urgency: The urgency, from 0, the most urgent one, to 7; None for the default one, 3.

	Returns:
		The urgency.

	Raises:
		ValueError: The urgency is out of its range.
	"""
	value = HTTP2_PRIORITY_DEFAULT_URGENCY if (urgency is None) else urgency
	if (not (0 <= value < HTTP2_PRIORITY_URGENCIES)):
		raise ValueError (f"The urgency {value} is not one from 0 to {HTTP2_PRIORITY_URGENCIES - 1}")

	return value

def http_middleware_added (errors: int) -> None:
	"""Raises when cerver could not add a middleware: its routes would be served without it, so the cerver is not started."""
	if (errors):
		raise RuntimeError ("The middleware was not added")

def http_endpoint_configure (
	endpoint: int,
	modifier: int | None = None, auth: int | None = None,
	max_body_size: int | None = None, cors: bool | None = None,
	authentication_with_body: bool | None = None,
	etag: bool | None = None, compression: bool | None = None,
	pool: str | bytes | None = None, body_streaming: bool | None = None,
	urgency: int | None = None, incremental: bool | None = None,
	before: tuple = (), after: tuple = (),
	limiter: int | None = None,
	timeout: int | None = None,
	timeout_answer: bool | None = None,
	cache: HttpCacheRoute | None = None
) -> None:
	"""Sets the settings of an endpoint that were given, the others are inherited from its groups.

	Args:
		endpoint: The HttpEndpoint.
		modifier: An HTTP_ROUTE_MODIFIER_* value, HTTP_ROUTE_MODIFIER_MULTI_PART to receive multi-part requests:
			without it they are answered with 415.
		auth: An HTTP_ROUTE_AUTH_TYPE_* value.
		max_body_size: The biggest body in bytes.
		cors: True to add Access-Control-Allow-Origin.
		authentication_with_body: True to authenticate after the body was received.
		etag: True to add a strong ETag.
		compression: True to compress with gzip.
		pool: The name of the pool of threads that handles its requests (http_cerver_pool_create ()).
		body_streaming: True to read the body by pieces with http_request_body_stream (), up to max_body_size; the
			request has no body in memory, and its JSON, form and multi-parts are not parsed. A multi-part request also
			needs HTTP_ROUTE_MODIFIER_MULTI_PART.
		urgency: The urgency of its responses in a connection of HTTP/2, from 0, the most urgent one, to 7.
		incremental: True when the client uses its responses as they arrive, like a video or an image. The priority of
			an endpoint has both values: the one that is not given is the default, 3 or False, not the one of a group.
		before: Python functions that run before the handler.
		after: Python functions that run after the handler.
		limiter: An HttpLimiter of the cerver, instead of the one of its groups, see http_cerver_limiter_create ().
		timeout: The milliseconds from the last byte of a request until its response starts, 0 for no time: with event
			loops, one that is still waiting for a thread by then is answered with 503 and its handler does not run. A
			handler asks for what it has left with http_receive_time_left (), and an async one awaits with http_in_time ().
		timeout_answer: True to answer 503 when the timeout ends while the handler runs, with event loops. The handler goes
			on in its thread and what it sends later is discarded, but the after of its http_json gets it as answered. It does
			nothing for an async handler: http_in_time () does. The handler can not open live events.
		cache: What HttpCache.route () returns, to keep the answers of a GET by their scope. A kept answer does not run
			the handler nor what it checks. The decorators of a route refuse one whose handler checks a signature; here the
			handler is not known, so who calls this function does not give it one.

	Raises:
		TypeError: The timeout is not a whole number.
		ValueError: The urgency or the timeout is out of its range, or cerver refused the cache.
	"""
	# before the endpoint gets any of the other settings
	actual_urgency = http_urgency_check (urgency)

	if (timeout is not None):
		lib_unsigned_check (timeout, LIB_U32_MAX, "timeout of an endpoint")

	settings = (
		(modifier, http_endpoint_set_modifier),
		(auth, http_endpoint_set_auth),
		(max_body_size, http_endpoint_set_max_body_size),
		(cors, http_endpoint_set_cors),
		(authentication_with_body, http_endpoint_set_authentication_with_body),
		(etag, http_endpoint_set_etag),
		(compression, http_endpoint_set_compression),
		(body_streaming, http_endpoint_set_body_streaming),
		(limiter, http_endpoint_set_limiter),
		(timeout, http_endpoint_set_timeout),
		(timeout_answer, http_endpoint_set_timeout_answer)
	)

	for value, setter in settings:
		if (value is not None):
			setter (endpoint, value)

	if (cache is not None):
		cache.set (endpoint)

	if (pool is not None):
		http_endpoint_set_pool (endpoint, lib_c_string (pool))

	if ((urgency is not None) or (incremental is not None)):
		http_endpoint_set_priority (endpoint, actual_urgency, bool (incremental))

	for middleware in before:
		http_middleware_added (http_endpoint_add_before (endpoint, http_before_middleware (middleware)))

	for middleware in after:
		http_middleware_added (http_endpoint_add_after (endpoint, http_after_middleware (middleware)))

def http_group_root_check (method: int | None, handler: Callable | None) -> None:
	"""Checks the endpoint of a group itself.

	Args:
		method: A REQUEST_METHOD_* value, or None.
		handler: The handler, or None.

	Raises:
		ValueError: If there is a method without a handler or a handler without a method.
	"""
	if ((method is None) != (handler is None)):
		raise ValueError ("The root of a group needs both its method and its handler")

def http_group_function_check (function: Any) -> None:
	"""Checks that a function with schemas has who answers their errors.

	Args:
		function: The Python function of a route, or its HttpHandler.

	Raises:
		TypeError: If the function has schemas and it is not below an HttpJson.
	"""
	if ((getattr (function, "http_schemas", None) is not None) and (getattr (function, "http_json", None) is None)):
		raise TypeError ("The schemas of a handler need the decorator of the JSON above them")

def http_groups_remember (http_cerver: Any, group: "HttpGroup") -> None:
	"""Remembers a top level group of a cerver, for what describes its routes.

	Args:
		http_cerver: The HttpCerver.
		group: The group.
	"""
	http_groups.setdefault (http_cerver, []).append (group)

def http_groups_forget (http_cerver: Any) -> None:
	"""Forgets the groups of an HttpCerver: its address can be the one of another cerver after it is released.

	cerver_teardown () does it for its cerver.

	Args:
		http_cerver: The HttpCerver.
	"""
	http_groups.pop (http_cerver, None)

def http_groups_release (cerver: int) -> None:
	"""Forgets the groups of the HttpCerver of a cerver that is going to be released, for cerver_teardown ().

	Args:
		cerver: The cerver.
	"""
	http_cerver = http_cerver_get (cerver)
	if (http_cerver):
		http_groups_forget (http_cerver)

cerver_releases.append (http_groups_release)

class HttpGroupRoute:
	"""A route that a group remembers: what the documentation of the service is made of.

	Attributes:
		group: The HttpGroup that has it.
		method: A REQUEST_METHOD_* value.
		path: The path relative to the group, empty for the endpoint of the group itself.
		function: The Python function, with what its decorators left in it; the HttpHandler when that was what was added.
		settings: The settings of the endpoint that were given.
	"""

	def __init__ (self, group: "HttpGroup", method: int, path: str, function: Any, settings: dict):
		self.group = group
		self.method = method
		self.path = path
		self.function = function
		self.settings = settings

	def full_path (self) -> str | None:
		"""Returns the path of the route from the root of the cerver, None if a group does not know its prefix."""
		result = None

		prefix = self.group.full_prefix ()
		if (prefix is not None):
			parts = [part for part in (prefix + PATH_SEPARATOR + self.path).split (PATH_SEPARATOR) if (part)]
			result = PATH_SEPARATOR + PATH_SEPARATOR.join (parts)

		return result

class HttpGroup:
	"""A group of routes with decorators.

	Example:
		api = HttpGroup.create (http_cerver, "api/items")

		@api.get ("/:id<objectid>")
		def item_handler (http_receive, request):
			...

	The handlers keep their signature (http_receive, request) and each decorator returns
	the HttpHandler that was registered.

	Attributes:
		group: The HttpGroup of cerver.
		http_cerver: The HttpCerver of a top level group, None when it was not given.
		prefix: Its prefix relative to its parent, None for the root.
		parent: The group that has it, None for a top level one.
		known: False when the group was wrapped without its prefix, its routes are not described.
		groups: Its subgroups.
		routes: The HttpGroupRoute of each endpoint that was added with the group.
	"""

	def __init__ (
		self, group: int,
		http_cerver: int | None = None, prefix: str | None = None, parent: "HttpGroup | None" = None
	):
		"""Wraps a group of cerver.

		Args:
			group: The HttpGroup.
			http_cerver: The HttpCerver of a top level group.
			prefix: Its prefix relative to its parent.
			parent: The group that has it.

		Raises:
			ValueError: If the group is None (cerver could not create it).
		"""
		if (not group):
			raise ValueError ("Failed to create the HTTP group, see the routes error of the cerver")

		self.group = group
		self.http_cerver = http_cerver
		self.prefix = prefix
		self.parent = parent
		self.known = (http_cerver is not None) or (parent is not None)
		self.groups = []
		self.routes = []

		if (parent is not None):
			parent.groups.append (self)

		elif (http_cerver is not None):
			http_groups_remember (http_cerver, self)

	@classmethod
	def create (
		cls, http_cerver: int, prefix: str | None = None,
		method: int | None = None, handler: Callable | None = None,
		listener: int | None = None, **settings
	) -> "HttpGroup":
		"""Creates a top level group, with the endpoint of the group itself when there is a handler.

		Args:
			http_cerver: The HttpCerver.
			prefix: The prefix of its paths, None for the root.
			method: The method of the endpoint of the group, like REQUEST_METHOD_GET.
			handler: The handler of the endpoint of the group.
			listener: The only listener that serves the group and its subgroups, None for all of them.
			**settings: The settings of that endpoint (see http_endpoint_configure ()).

		Returns:
			The group.

		Raises:
			ValueError: If the group could not be created or its root is incomplete.
		"""
		# the root is checked before the group is created, so an error leaves no group in the cerver
		http_group_root_check (method, handler)

		group = cls (http_cerver_group_create (http_cerver, lib_c_string (prefix)), http_cerver, prefix)

		group.listener_set (listener)

		group.root_set (method, handler, **settings)

		return group

	def subgroup (
		self, prefix: str,
		method: int | None = None, handler: Callable | None = None,
		listener: int | None = None, **settings
	) -> "HttpGroup":
		"""Creates a group inside this one, with the endpoint of the group itself when there is a handler.

		Args:
			prefix: The prefix relative to this group.
			method: The method of the endpoint of the group.
			handler: The handler of the endpoint of the group.
			listener: The only listener that serves the group, None for the one of this group.
			**settings: The settings of that endpoint.

		Returns:
			The group.
		"""
		http_group_root_check (method, handler)

		group = HttpGroup (http_group_create (self.group, lib_c_string (prefix)), None, prefix, self)

		group.listener_set (listener)

		group.root_set (method, handler, **settings)

		return group

	def full_prefix (self) -> str | None:
		"""Returns the prefix of the group from the root of the cerver, None if it or a parent does not know its own."""
		result = None

		if (self.known):
			above = "" if (self.parent is None) else self.parent.full_prefix ()
			if (above is not None):
				result = above + PATH_SEPARATOR + (self.prefix or "")

		return result

	def remember (self, method: int, path: str, function: Any, settings: dict) -> None:
		"""Remembers a route that was added to the group.

		Args:
			method: A REQUEST_METHOD_* value.
			path: The path relative to the group.
			function: The Python function, or its HttpHandler.
			settings: The settings of the endpoint.
		"""
		self.routes.append (HttpGroupRoute (self, method, path, function, settings))

	def listener_set (self, listener: int | None) -> None:
		"""Serves the group and its subgroups only in one listener, if there is one.

		Args:
			listener: The id of the listener, None to inherit the one of its parent (every listener without one).
		"""
		if (listener is not None):
			http_group_set_listener (self.group, listener)

	def root (self, method: int, handler: Callable, **settings) -> int | None:
		"""Adds the handler as the endpoint of the method in the path of the group itself.

		Args:
			method: A REQUEST_METHOD_* value.
			handler: The handler.
			**settings: The settings of the endpoint.

		Returns:
			The HttpEndpoint, None on error (the cerver will not start).
		"""
		http_group_function_check (handler)
		http_async_check (handler, settings)
		http_cache_check (handler, method, settings)

		endpoint = http_group_root_add (self.group, method, http_handler (handler))

		if (endpoint):
			http_endpoint_configure (endpoint, **settings)
			self.remember (method, HTTP_GROUP_ROOT_PATH, handler, settings)

		return endpoint

	def root_set (self, method: int | None, handler: Callable | None, **settings) -> None:
		"""Adds the endpoint of the group itself if there is a handler.

		Args:
			method: A REQUEST_METHOD_* value, or None.
			handler: The handler, or None.
			**settings: The settings of the endpoint.

		Raises:
			ValueError: If there is a method without a handler or a handler without a method.
		"""
		http_group_root_check (method, handler)

		if (handler is not None):
			self.root (method, handler, **settings)

	def add (self, method: int, path: str, handler: Callable, **settings) -> int | None:
		"""Adds the handler as the endpoint of the method in a path relative to the group.

		Args:
			method: A REQUEST_METHOD_* value.
			path: The path, like "/:id<objectid>".
			handler: The handler.
			**settings: The settings of the endpoint.

		Returns:
			The HttpEndpoint, None on error (the cerver will not start).

		Raises:
			TypeError: If the handler has schemas and it is not below an HttpJson.
		"""
		return self.register (method, path, http_handler (handler), handler, settings)

	def register (self, method: int, path: str, handler: HttpHandler, function: Any, settings: dict) -> int | None:
		"""Adds a kept handler as an endpoint and remembers the function that it came from.

		Args:
			method: A REQUEST_METHOD_* value.
			path: The path relative to the group.
			handler: The HttpHandler.
			function: The Python function of the handler, or the handler itself.
			settings: The settings of the endpoint.

		Returns:
			The HttpEndpoint, None on error (the cerver will not start).
		"""
		http_group_function_check (function)
		http_async_check (function, settings)
		http_cache_check (function, method, settings)

		endpoint = http_group_route_add (self.group, method, lib_c_string (path), handler)

		if (endpoint):
			http_endpoint_configure (endpoint, **settings)
			self.remember (method, path, function, settings)

		return endpoint

	def route (self, method: int, path: str, **settings) -> Callable [[Callable], Any]:
		"""Returns a decorator that adds the function as the endpoint of a method and a path.

		Args:
			method: A REQUEST_METHOD_* value.
			path: The path relative to the group.
			**settings: The settings of the endpoint.

		Returns:
			The decorator, it returns the registered HttpHandler.
		"""
		def decorator (function: Callable) -> HttpHandler:
			handler = http_handler (function)
			self.register (method, path, handler, function, settings)
			return handler

		return decorator

	def get (self, path: str, **settings) -> Callable:
		"""Returns a decorator of a GET endpoint, see route ()."""
		return self.route (REQUEST_METHOD_GET, path, **settings)

	def head (self, path: str, **settings) -> Callable:
		"""Returns a decorator of a HEAD endpoint, a GET one already answers HEAD."""
		return self.route (REQUEST_METHOD_HEAD, path, **settings)

	def post (self, path: str, **settings) -> Callable:
		"""Returns a decorator of a POST endpoint, see route ()."""
		return self.route (REQUEST_METHOD_POST, path, **settings)

	def put (self, path: str, **settings) -> Callable:
		"""Returns a decorator of a PUT endpoint, see route ()."""
		return self.route (REQUEST_METHOD_PUT, path, **settings)

	def patch (self, path: str, **settings) -> Callable:
		"""Returns a decorator of a PATCH endpoint, see route ()."""
		return self.route (REQUEST_METHOD_PATCH, path, **settings)

	def delete (self, path: str, **settings) -> Callable:
		"""Returns a decorator of a DELETE endpoint, see route ()."""
		return self.route (REQUEST_METHOD_DELETE, path, **settings)

	def options (self, path: str, **settings) -> Callable:
		"""Returns a decorator of an OPTIONS endpoint, cerver answers OPTIONS by itself otherwise."""
		return self.route (REQUEST_METHOD_OPTIONS, path, **settings)

	def before (self, function: Callable) -> HttpBeforeMiddleware:
		"""Adds a middleware that runs before the handlers of the group, usable as a decorator.

		Args:
			function: A Python function (http_receive, request) that returns an HTTP_MIDDLEWARE_RESULT_*.

		Returns:
			The HttpBeforeMiddleware.
		"""
		middleware = http_before_middleware (function)
		http_middleware_added (http_group_add_before (self.group, middleware))
		return middleware

	def after (self, function: Callable) -> HttpAfterMiddleware:
		"""Adds a middleware that runs after the handlers of the group, usable as a decorator.

		Args:
			function: A Python function (http_receive, request).

		Returns:
			The HttpAfterMiddleware.
		"""
		middleware = http_after_middleware (function)
		http_middleware_added (http_group_add_after (self.group, middleware))
		return middleware

	def on_startup (self, function: Callable) -> Callable:
		"""Adds a function, async or not, that runs inside of the loop of the async handlers before its first coroutine,
		like the one that opens a client that they await. The loop is one for the process, not one for each group.

		Args:
			function: The function, without arguments.

		Returns:
			The same function.
		"""
		return http_async.on_startup (function)

	def on_shutdown (self, function: Callable) -> Callable:
		"""Adds a function, async or not, that runs inside of the loop of the async handlers when it stops
		(http_async_stop ()), after its last request.

		Args:
			function: The function, without arguments.

		Returns:
			The same function.
		"""
		return http_async.on_shutdown (function)

	def pool (self, name: str | bytes | None) -> None:
		"""Sets the pool of threads that handles the requests of the endpoints of the group.

		Args:
			name: The name of a pool of the cerver (http_cerver_pool_create ()), None for its thpool.
		"""
		http_group_set_pool (self.group, lib_c_string (name))

	def timeout (self, milliseconds: int, answer: bool | None = None) -> None:
		"""Sets the time of the requests of the endpoints of the group, like the timeout of an endpoint.

		Args:
			milliseconds: The milliseconds, 0 for no time.
			answer: The timeout_answer of its endpoints, None to inherit the one of the group that has this one.

		Raises:
			TypeError: They are not a whole number.
			ValueError: They are out of their range.
		"""
		http_group_set_timeout (self.group, lib_unsigned_check (milliseconds, LIB_U32_MAX, "timeout of a group"))

		if (answer is not None):
			http_group_set_timeout_answer (self.group, answer)

def http_group (
	http_cerver: int, prefix: str | None = None,
	method: int | None = None, handler: Callable | None = None,
	listener: int | None = None, **settings
) -> HttpGroup:
	"""Creates a top level group, see HttpGroup.create ().

	Args:
		http_cerver: The HttpCerver.
		prefix: The prefix of its paths, None for the root.
		method: The method of the endpoint of the group.
		handler: The handler of the endpoint of the group.
		listener: The only listener that serves the group and its subgroups, None for all of them.
		**settings: The settings of that endpoint.

	Returns:
		The group.
	"""
	return HttpGroup.create (http_cerver, prefix, method, handler, listener, **settings)
