"""The deferred responses: a handler returns without answering, and any thread completes its request later."""

from ctypes import CFUNCTYPE
from ctypes import c_void_p, c_int, c_uint8, c_uint32
from typing import TypeAlias

from ...lib import lib_function

__all__ = [
	"HttpDeferredAbandon",
	"HTTP_DEFERRED_ABANDON_TIMEOUT", "HTTP_DEFERRED_ABANDON_CLIENT", "HTTP_DEFERRED_ABANDON_STOP",
	"HTTP_CERVER_DEFAULT_DEFERRED_TIMEOUT",
	"HttpDeferredAbandoned", "HttpDeferredDelete",
	"http_receive_defer", "http_receive_defer_with", "http_receive_complete",
	"http_cerver_set_deferred_timeout"
]

HttpDeferredAbandon: TypeAlias = c_int # type: ignore

# it was not completed in time: its client was answered with 503, or cut
HTTP_DEFERRED_ABANDON_TIMEOUT = 1
# its client left
HTTP_DEFERRED_ABANDON_CLIENT = 2
# the cerver stops and the time of its drain ended
HTTP_DEFERRED_ABANDON_STOP = 3

# the milliseconds that a deferred request waits when the cerver does not say another time
HTTP_CERVER_DEFAULT_DEFERRED_TIMEOUT = 60000

# void (*) (const HttpDeferredAbandon, void *), the notice that nobody waits for a deferred response
HttpDeferredAbandoned: TypeAlias = CFUNCTYPE (None, c_int, c_void_p) # type: ignore

# void (*) (void *), releases the args of the notice
HttpDeferredDelete: TypeAlias = CFUNCTYPE (None, c_void_p) # type: ignore

http_receive_defer = lib_function (
	"http_receive_defer", [c_void_p], c_uint8,
	"""Defers the response of a request: its handler returns without answering it, and the request waits until
	http_receive_complete ().

	The receive, the request and its values stay valid until the request is completed. With event loops the request
	waits without a thread; without them the thread of the handler waits, and no thread is saved. The middlewares that
	run after the handler run in the thread that completes the request.

	A deferred request must be completed, once, also when its client left or its time ended: its memory and its
	connection are kept until then. The functions async of a group do it by themselves.

	Args:
		http_receive: The HttpReceive, in the thread of its handler.

	Returns:
		0 when the response is deferred. 1 when it is not, and the request ends when its handler returns: a call outside
		of the handler of an endpoint or from another thread, a second call, a WebSocket or a body that is read by pieces.
	"""
)

http_receive_defer_with = lib_function (
	"http_receive_defer_with", [c_void_p, c_void_p, c_void_p, c_void_p], c_uint8,
	"""Defers the response of a request, with a notice when nobody waits for it anymore.

	The notice runs in a thread of cerver that serves other clients: it must not wait, only tell the one that has
	the work. The request is still completed by the one that has it. The notice can run before the handler returns.

	Args:
		http_receive: The HttpReceive, in the thread of its handler.
		abandoned: An HttpDeferredAbandoned kept by the caller, called once at most with (reason, args), or None.
		args: An address or a number that is passed to the notice.
		delete_args: An HttpDeferredDelete kept by the caller, called once when neither the notice nor the request use
			the args, or None.

	Returns:
		0 when the response is deferred, 1 when it is not (http_receive_defer ()) and the args are still of the caller.
	"""
)

http_receive_complete = lib_function (
	"http_receive_complete", [c_void_p], c_uint8,
	"""Completes a request whose response was deferred, from any thread: one without a response is answered with 500.

	It is called once for each deferred request. The receive and the request are not valid after this call: their
	memory can be the one of another request.

	Args:
		http_receive: The HttpReceive.

	Returns:
		0 when the request was completed, 1 for a request that is not deferred or that cerver already gave up on,
		that ends now.
	"""
)

http_cerver_set_deferred_timeout = lib_function (
	"http_cerver_set_deferred_timeout", [c_void_p, c_uint32], None,
	"""Sets how long a deferred request waits for http_receive_complete (), from http_receive_defer ().

	A request that is not completed in time is answered with 503, or cut when its response already started.

	Args:
		http_cerver: The HttpCerver.
		timeout: The milliseconds, HTTP_CERVER_DEFAULT_DEFERRED_TIMEOUT by default; 0 for no limit.
	"""
)
