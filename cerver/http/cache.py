"""The memory of the responses of an endpoint: one request computes an answer, and the ones that can ask for it get it.

A kept answer skips the handler, and with it every permission that the handler checks. What separates the answer of a
request from the one of another is the scope of its route: that is why there is no way to keep a route without one.
"""

from ctypes import CFUNCTYPE
from ctypes import c_void_p, c_bool, c_char_p, c_size_t, c_uint8, c_uint32
from typing import Any, Callable, TypeAlias

from ..callbacks import callback_failed, callback_keep
from ..lib import LIB_SIZE_MAX
from ..lib import lib, lib_c_string, lib_function, lib_unsigned_check

from .coroutines import http_async_is_declared
from .requests.methods import REQUEST_METHOD_GET
from .routes import HttpHandler

__all__ = [
	"HTTP_CACHE_KEY_SIZE", "HTTP_CACHE_NAME_SIZE", "HTTP_CACHE_MAX_SECONDS",
	"HTTP_CACHE_TAG_SIZE", "HTTP_CACHE_REQUEST_TAGS",
	"HttpCacheScope",
	"http_cache_key_add", "http_cache_key_add_string",
	"http_cache_scope_public", "http_cache_scope_credentials",
	"http_cerver_create_cache", "http_endpoint_set_cache", "http_receive_add_cache_tag",
	"http_cache_invalidate", "http_cache_invalidate_all", "http_cache_set_header",
	"HttpCacheKey", "HttpCacheRoute", "HttpCache",
	"http_cache_check", "http_cache_tag"
]

# the bytes of a key: the parts of its scope, the scheme, the host, the path and the query of its request
HTTP_CACHE_KEY_SIZE = 1024

# the bytes of the name of a cache and of a tag, with their ending NUL
HTTP_CACHE_NAME_SIZE = 32
HTTP_CACHE_TAG_SIZE = 64

# the most seconds that an answer is kept
HTTP_CACHE_MAX_SECONDS = 3600

# the tags that the answer of a request can have
HTTP_CACHE_REQUEST_TAGS = 8

TEXT_ENCODING = "utf-8"

# bool (*) (const HttpReceive *, const HttpRequest *, HttpCacheKey *), what separates the answers of a route
HttpCacheScope: TypeAlias = CFUNCTYPE (c_bool, c_void_p, c_void_p, c_void_p) # type: ignore

http_cache_key_add = lib_function (
	"http_cache_key_add", [c_void_p, c_char_p, c_size_t], c_uint8,
	"""Adds a part to the key of a request, with its length: ("ab", "c") is not ("a", "bc").

	Args:
		key: The address of the key that a scope of C gets; the one of Python has HttpCacheKey.add ().
		data: The bytes of the part.
		length: How many they are.

	Returns:
		0 when the part was added, 1 when it was not: the key is never used after it.
	"""
)

http_cache_key_add_string = lib_function (
	"http_cache_key_add_string", [c_void_p, c_char_p], c_uint8,
	"""Adds a string to the key of a request, up to its NUL.

	Args:
		key: The address of the key.
		string: The part, as bytes.

	Returns:
		0 when the part was added, 1 when it was not: the key is never used after it.
	"""
)

http_cache_scope_public = lib_function (
	"http_cache_scope_public", [c_void_p, c_void_p, c_void_p], c_bool,
	"""The scope of a route that answers the same to everyone, HttpCache.PUBLIC gives it to a route."""
)

http_cache_scope_credentials = lib_function (
	"http_cache_scope_credentials", [c_void_p, c_void_p, c_void_p], c_bool,
	"""The scope that separates the answers by the Authorization and the Cookie of their requests, HttpCache.CREDENTIALS
	gives it to a route."""
)

http_cerver_create_cache = lib_function (
	"http_cerver_create_cache", [c_void_p, c_char_p, c_size_t], c_void_p,
	"""Creates a cache of responses in a cerver, before it starts; the cerver releases it. HttpCache does it.

	Args:
		http_cerver: The HttpCerver.
		name: The name, the label of its metrics, as bytes.
		max_bytes: The memory that its answers can take.

	Returns:
		The HttpCache of C, None on error.
	"""
)

http_endpoint_set_cache = lib_function (
	"http_endpoint_set_cache", [c_void_p, c_void_p, c_uint32, HttpCacheScope], c_uint8,
	"""Keeps the answers of an endpoint in a cache; the cache setting of a route does it.

	Args:
		endpoint: The HttpEndpoint of a GET.
		cache: The HttpCache of C.
		seconds: How long an answer is kept, up to HTTP_CACHE_MAX_SECONDS.
		scope: An HttpCacheScope kept by the caller. Without one nothing is kept.

	Returns:
		0 on success, 1 on error: then nothing of the endpoint is kept.
	"""
)

http_receive_add_cache_tag = lib_function (
	"http_receive_add_cache_tag", [c_void_p, c_char_p], None,
	"""Adds a tag to the answer that a handler is computing, to invalidate it later; http_cache_tag () takes a text.

	Args:
		http_receive: The HttpReceive, before the request ends.
		tag: The tag as bytes, of less than HTTP_CACHE_TAG_SIZE. An answer with one that is not valid, or with more than
			HTTP_CACHE_REQUEST_TAGS, is not kept.
	"""
)

http_cache_invalidate = lib_function (
	"http_cache_invalidate", [c_void_p, c_char_p], None,
	"""Invalidates the answers of a cache that have a tag.

	Args:
		cache: The HttpCache of C.
		tag: The tag as bytes, one that is not valid invalidates every answer.
	"""
)

http_cache_invalidate_all = lib_function (
	"http_cache_invalidate_all", [c_void_p], None,
	"""Invalidates every answer of a cache.

	Args:
		cache: The HttpCache of C.
	"""
)

http_cache_set_header = lib_function (
	"http_cache_set_header", [c_void_p, c_bool], None,
	"""Sets whether the responses say where they came from (X-Cache: hit or miss) and how old a kept one is (Age).

	Args:
		cache: The HttpCache of C.
		enabled: True to say it, False by default.
	"""
)

class HttpCacheKey:
	"""The key of a request, that its scope completes: what separates its answer from the one of another request.

	It is only valid inside of its scope: later it adds nothing.
	"""

	__slots__ = ("address", )

	def __init__ (self, address: int | None):
		self.address = address

	def add (self, part: str | bytes | None) -> None:
		"""Adds a part. After one that is None or empty, or that does not fit, the request does not use the cache.

		Every request adds the same parts in the same order. A key does not know what a part is, so one that is only added
		when it came can be taken for another one: it is added always and with its name, like f"user:{user or ''}".

		Args:
			part: The part, a str is added as utf-8. A number is an error: it is written as a text by who knows its format.

		Raises:
			TypeError: If the part is of another type. The request does not use the cache.
			UnicodeEncodeError: If the text can not be utf-8. The request does not use the cache.
		"""
		data = None

		try:
			if ((part is not None) and (not isinstance (part, (str, bytes)))):
				raise TypeError (f"A part of the key of a cache is a str or bytes, not {type (part).__name__}")

			data = part.encode (TEXT_ENCODING) if (isinstance (part, str)) else part

		finally:
			# C remembers a part that it refused and never uses that key, also when the scope catches the exception
			http_cache_key_add (self.address, data, len (data or b""))

def http_cache_scope (function: Callable) -> Callable:
	"""Returns the function of a scope for C: only True uses the cache, and never after an exception.

	Args:
		function: A Python function (http_receive, request, key).
	"""
	def scope (http_receive: int, request: int, address: int) -> bool:
		result = False
		key = HttpCacheKey (address)

		# also a SystemExit: ctypes ignores it, and C would read what was in its memory
		try:
			result = function (http_receive, request, key)
			if (not isinstance (result, bool)):
				raise TypeError ("The scope of a cache returns True or False")

		except BaseException as error:
			result = False

			# C never uses this key again, whatever it reads as the result
			key.add (None)
			callback_failed (error)

		finally:
			# the memory of the key is of another request later
			key.address = None

		return result

	return scope

class HttpCacheRoute:
	"""How the answers of a route are kept, made by HttpCache.route () for the cache setting of the route."""

	__slots__ = ("cache", "seconds", "scope")

	def __init__ (self, cache: "HttpCache", seconds: int, scope: Any):
		self.cache = cache
		self.seconds = seconds
		self.scope = scope

	def set (self, endpoint: int) -> None:
		"""Sets the cache of an endpoint.

		Args:
			endpoint: The HttpEndpoint.

		Raises:
			ValueError: If cerver refused it.
		"""
		if (http_endpoint_set_cache (endpoint, self.cache.cache, self.seconds, self.scope)):
			raise ValueError ("The cache of the route was not set")

class HttpCache:
	"""The answers of some routes of a cerver, kept to give them to the next requests that can ask for them.

	Example:
		boards = HttpCache (http_cerver, "boards", max_bytes=64 * 1024 * 1024)

		def board_scope (http_receive, request, key):
			user = http_request_get_decoded_json (request)
			if (user is None):
				return False

			key.add (user["organization"])
			key.add (user["role"])

			return True

		@api.get ("/boards/:id", cache=boards.route (seconds=30, scope=board_scope))
		@http_json
		def board (http_receive, request):
			http_cache_tag (http_receive, "boards")
			...

	**A kept answer skips the handler and every permission that it checks.** The scope adds to the key all that the
	handler looks at to answer or to allow the answer, but for the url: the organization, the role or the user of who
	asks, a header, its address. One that it leaves out gives the answer of a person to another one.

	It only keeps answers with CERVER_HANDLER_TYPE_EVENTS. Each process has its own cache. It is released with its
	cerver: it must not be used after cerver_teardown () or cerver_run ().

	Attributes:
		cache: The HttpCache of C, released with its cerver.
		http_cerver: The HttpCerver that has it.
		PUBLIC: The scope of a route that answers the same to everyone. A cerver with one in a route with authentication
			does not start.
		CREDENTIALS: The scope of a route whose answers are only of the Authorization and the Cookie of their requests. A
			cerver with one in a route that authenticates by a certificate or by a function of its own does not start.
	"""

	# the functions of C themselves: cerver knows them by their address, a function of Python that returns True is not public
	PUBLIC = HttpCacheScope (("http_cache_scope_public", lib))
	CREDENTIALS = HttpCacheScope (("http_cache_scope_credentials", lib))

	def __init__ (self, http_cerver: int, name: str, max_bytes: int, header: bool = False):
		"""Creates the cache, before the cerver starts.

		Args:
			http_cerver: The HttpCerver.
			name: The name, the label of its metrics, of less than HTTP_CACHE_NAME_SIZE bytes.
			max_bytes: The memory that its answers can take. One greater than a sixteenth of it is not kept.
			header: True to say X-Cache and Age in the responses. They tell a client that someone with its same scope
				asked for the same before.

		Raises:
			TypeError: If the memory is not a whole number.
			ValueError: If the memory does not fit in C, or cerver could not create the cache.
		"""
		lib_unsigned_check (max_bytes, LIB_SIZE_MAX, "memory of a cache")

		self.http_cerver = http_cerver
		self.cache = http_cerver_create_cache (http_cerver, lib_c_string (name), max_bytes)
		if (not self.cache):
			raise ValueError ("The cache was not created: its name or its memory is not valid")

		http_cache_set_header (self.cache, header)

	def route (self, *, seconds: int, scope: Callable) -> HttpCacheRoute:
		"""Returns the cache setting of a GET route.

		Args:
			seconds: How long an answer is kept, from 1 to HTTP_CACHE_MAX_SECONDS.
			scope: A Python function (http_receive, request, key) that adds the parts of the key with key.add () and
				returns True; with False, without a part or after an exception, the handler runs and nothing is kept. It
				runs in a thread of cerver after the authentication and the before middlewares, maybe more than once for a
				request: it must not answer it nor wait. HttpCache.PUBLIC or HttpCache.CREDENTIALS instead of a function.

		Returns:
			The setting.

		Raises:
			TypeError: Without a scope, with one that is not a function of Python or that is async, or with seconds that
				are not a whole number.
			ValueError: If the seconds are out of their range.
		"""
		lib_unsigned_check (seconds, HTTP_CACHE_MAX_SECONDS, "time of a cache")
		if (seconds == 0):
			raise ValueError ("An answer is kept at least one second")

		if ((scope is not HttpCache.PUBLIC) and (scope is not HttpCache.CREDENTIALS)):
			# C would read what was in its memory after the exception of a callback that was made without http_cache_scope ()
			if ((not callable (scope)) or isinstance (scope, HttpCacheScope)):
				raise TypeError ("The scope of a cache is a function, HttpCache.PUBLIC or HttpCache.CREDENTIALS")

			if (http_async_is_declared (scope)):
				raise TypeError ("The scope of a cache can not be async")

			# cerver calls it for as long as it lives
			scope = callback_keep (HttpCacheScope (http_cache_scope (scope)))

		return HttpCacheRoute (self, seconds, scope)

	def invalidate (self, tag: str) -> None:
		"""Invalidates the answers that have a tag: after it returns, no request gets one that started to be computed
		before the call. It is called after the change was written.

		Args:
			tag: The tag. One that is empty or too long invalidates every answer.
		"""
		http_cache_invalidate (self.cache, lib_c_string (tag))

	def invalidate_all (self) -> None:
		"""Invalidates every answer, also the ones without tags."""
		http_cache_invalidate_all (self.cache)

def http_cache_check (function: Any, method: int, settings: dict) -> None:
	"""Checks the cache setting of a route, before its endpoint is added.

	Args:
		function: The Python function of the route, or its HttpHandler.
		method: The REQUEST_METHOD_* value of the route.
		settings: The settings of the route.

	Raises:
		TypeError: If it is not what HttpCache.route () returns, like the HttpCache itself, or if the function checks a
			signature: a kept answer would be given without it. An HttpHandler that http_handler () did not make is
			refused too, nobody knows if its function does.
		ValueError: If the route is not a GET.
	"""
	cache = settings.get ("cache")

	if (cache is not None):
		if (not isinstance (cache, HttpCacheRoute)):
			raise TypeError ("The cache of a route is the one of HttpCache.route (), with its seconds and its scope")

		if (method != REQUEST_METHOD_GET):
			raise ValueError ("Only the answers of a GET are kept")

		is_signed = getattr (function, "http_signed", None)
		if (is_signed):
			raise TypeError ("A route that checks a signature has no cache: a kept answer does not run its check")

		if ((is_signed is None) and isinstance (function, HttpHandler)):
			raise TypeError ("The HttpHandler of a route with a cache is made with http_handler (): it could check a signature")

def http_cache_tag (http_receive: Any, *tags: str) -> None:
	"""Adds tags to the answer that a handler is computing, to invalidate it later with HttpCache.invalidate ().

	Args:
		http_receive: What the handler got.
		*tags: The tags. An answer with one that is empty or too long, or with more than HTTP_CACHE_REQUEST_TAGS, is not
			kept. They do nothing in a route without a cache.
	"""
	for tag in tags:
		http_receive_add_cache_tag (http_receive, lib_c_string (tag))
