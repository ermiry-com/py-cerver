"""The limiters: how many requests a client can do, and how many can be handled at the same time (since cerver 2.1b-40)."""

import hashlib
import traceback

from ctypes import CFUNCTYPE, c_char_p, c_size_t, c_uint, c_void_p, memmove
from types import NoneType
from typing import Callable, TypeAlias

from ...callbacks import callback_failures, callback_number, callback_wrap
from ...lib import lib_c_string, lib_function
from ...utils.log import cerver_log_error

__all__ = [
	"HTTP_LIMITER_DEFAULT_MAX_CLIENTS", "HTTP_LIMITER_KEY_SIZE",
	"HttpLimiterKey",
	"http_cerver_limiter_create",
	"http_limiter_set_rate", "http_limiter_set_max_concurrent", "http_limiter_set_max_clients",
	"http_limiter_set_key", "http_limiter_key",
	"http_cerver_set_limiter"
]

# the clients that a limiter remembers by default, and the most bytes of the key of one
HTTP_LIMITER_DEFAULT_MAX_CLIENTS = 65536
HTTP_LIMITER_KEY_SIZE = 128

# size_t (*) (const HttpReceive *, const HttpRequest *, char *), writes the key of a client and returns its length
HttpLimiterKey: TypeAlias = CFUNCTYPE (c_size_t, c_void_p, c_void_p, c_void_p) # type: ignore

# with callback_wrap (), a function that fails does not limit the rate, like the one of http_limiter_key ()
callback_failures[HttpLimiterKey] = (0, callback_number)

http_cerver_limiter_create = lib_function (
	"http_cerver_limiter_create", [c_void_p, c_char_p], c_void_p,
	"""Creates a limiter without limits, the cerver deletes it.

	It is set in the cerver, in a group, in an endpoint or in a route before the cerver starts; the ones that share a
	limiter also share its counters. A client over the rate is answered with 429 before it is authenticated, and a
	request without a place with 503 before its body is received, both with a Retry-After; a route that authenticates
	with the body takes its place after it. The admin, the health and the ready routes of cerver and the OPTIONS
	requests have no limits, and each process has its own counters. Each stream of HTTP/2 is a request, and a rejected
	one does not end its connection; a WebSocket only has a place during its upgrade.

	Args:
		http_cerver: The HttpCerver.
		name: The name for the logs and the metrics, unique in the cerver, as bytes.

	Returns:
		The HttpLimiter, None with an empty or a repeated name.
	"""
)

http_limiter_set_rate = lib_function (
	"http_limiter_set_rate", [c_void_p, c_uint, c_uint, c_uint], None,
	"""Sets how many requests each client can do in a time, they come back one by one.

	With 20 in 1000 milliseconds, a client gets one back every 50 milliseconds. Behind a proxy set its trusted
	proxies too (http_cerver_set_trusted_proxies ()), or all its clients are the same one.

	Args:
		limiter: The HttpLimiter.
		requests: The requests, 0 removes the limit.
		milliseconds: The time, 0 removes the limit.
		burst: The requests that a client can do at once, 0 is taken as 1.
	"""
)

http_limiter_set_max_concurrent = lib_function (
	"http_limiter_set_max_concurrent", [c_void_p, c_uint], None,
	"""Sets how many requests of all the clients can be handled at the same time.

	The place of a request of HTTP/1.1 is taken before its body, so slow uploads keep their places. The one of a request
	of HTTP/2 is taken when its body is complete, or with its headers when its handler reads the body by pieces.
	It is free after its response was sent, so the next request of a client that just got its response can still find the
	limiter full.

	Args:
		limiter: The HttpLimiter.
		max_concurrent: The requests, 0 removes the limit (the default).
	"""
)

http_limiter_set_max_clients = lib_function (
	"http_limiter_set_max_clients", [c_void_p, c_uint], None,
	"""Sets how many clients are remembered to limit their rate, with around 21 bytes for each one.

	With more clients than these, the ones that would be free the soonest are forgotten and get their burst back.

	Args:
		limiter: The HttpLimiter.
		max_clients: The clients, rounded up to a power of 2; 0 uses HTTP_LIMITER_DEFAULT_MAX_CLIENTS.
	"""
)

http_limiter_set_key = lib_function (
	"http_limiter_set_key", [c_void_p, HttpLimiterKey], None,
	"""Sets how a client is told from the others, by default its address (http_request_get_client_ip ()).

	Args:
		limiter: The HttpLimiter.
		key: An HttpLimiterKey kept by the caller, like the one of http_limiter_key (); an empty HttpLimiterKey () uses
			the address.
	"""
)

http_cerver_set_limiter = lib_function (
	"http_cerver_set_limiter", [c_void_p, c_void_p], None,
	"""Sets the limiter of every request of a cerver, it is checked before the one of the route.

	Args:
		http_cerver: The HttpCerver.
		limiter: An HttpLimiter of the same cerver, or None.
	"""
)

def http_limiter_key (function: Callable) -> HttpLimiterKey:
	"""Creates the key of a limiter from a function that returns it.

	Example:
		def client_key (http_receive, request):
			api_key = http_request_get_custom_header_string (request, "X-Api-Key")

			return f"key:{api_key}" if (api_key) else f"ip:{http_request_get_client_ip_string (request)}"

		http_limiter_set_key (limiter, http_limiter_key (client_key))

	The function runs before the request is authenticated and without its body, in many threads. The client writes its
	headers: a request without the expected one needs another key, like its address, and one that sends a new value each
	time is a new client each time. The default key, that takes the first 64 bits of an IPv6 address, does not have that
	problem. An exception of the function, or a key of another type, goes to the log, and the rate of that request is
	not limited.

	Args:
		function: A Python function (http_receive, request) that returns the key as a str or bytes; None or an empty one
			do not limit the rate of the request.

	Returns:
		The HttpLimiterKey, kept for as long as the process lives.
	"""
	def limiter_key (http_receive: int, request: int, key: int) -> int:
		# an exception that leaves the callback gives C a length that no one set
		try:
			value = function (http_receive, request)
			if (not isinstance (value, (str, bytes, NoneType))):
				raise TypeError (f"a key is a str, bytes or None, not {type (value).__name__}")

			value = lib_c_string (value) or b""

			# two long keys with the same start are not the same client
			if (len (value) > HTTP_LIMITER_KEY_SIZE):
				value = hashlib.sha256 (value).digest ()

			memmove (key, value, len (value))
			length = len (value)

		except BaseException as error:
			# the repr () of an exception can fail, and its text can have a surrogate, that utf-8 does not have
			reason = "".join (traceback.format_exception_only (error)).strip ()
			cerver_log_error (b"The key of a limiter failed: " + reason.encode ("utf-8", "backslashreplace"))
			length = 0

		return length

	return callback_wrap (limiter_key, HttpLimiterKey)
