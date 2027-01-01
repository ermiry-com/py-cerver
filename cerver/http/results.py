"""Handlers that return their data: it is encoded and answered with its status, its headers and its errors."""

import functools
import inspect
import threading
import time

from json import JSONEncoder
from typing import Any, Callable

from ..lib import lib_c_string
from ..utils.log import LOG_TRACEBACK_SIZE, cerver_log_traceback

from .cerver.receive import HTTP_STAGE_RESPONSE, http_receive_get_stage
from .content import HTTP_CONTENT_TYPE_JSON
from .coroutines import HTTP_ASYNC_BUSY_ERROR, HTTP_ASYNC_HANDLED
from .coroutines import HttpAsyncAbandoned, HttpAsyncPending, HttpAsyncStopped
from .coroutines import http_async, http_async_discard, http_async_is_awaitable, http_async_is_declared
from .requests.body import http_request_body_is_streaming
from .responses.core import http_response_add_content_length_header, http_response_add_content_type_header
from .responses.core import http_response_create, http_response_delete, http_response_send
from .responses.core import http_response_fields, http_response_fields_add, http_response_fields_have
from .routes import HttpHandler
from .status import HTTP_STATUS_OK, HTTP_STATUS_NO_CONTENT, HTTP_STATUS_RESET_CONTENT
from .status import HTTP_STATUS_NOT_MODIFIED, HTTP_STATUS_INTERNAL_SERVER_ERROR, HTTP_STATUS_SERVICE_UNAVAILABLE
from .cerver.deferred import HTTP_DEFERRED_ABANDON_CLIENT

__all__ = [
	"HTTP_JSON_RESPONDED", "HTTP_JSON_SERVER_ERROR",
	"HttpResult", "HttpError",
	"http_json_encode", "http_json_log_error", "http_json_is_responded", "http_json_response",
	"HttpJson", "http_json"
]

# what a handler that already sent its own response returns
HTTP_JSON_RESPONDED = object ()

# the body of the 500 of an exception, whose text is only for the log
HTTP_JSON_SERVER_ERROR = {"error": "Internal error!"}

HTTP_JSON_STATUS_MIN = 200
HTTP_JSON_STATUS_MAX = 599

# the responses that never have a body
HTTP_JSON_EMPTY_STATUSES = (HTTP_STATUS_NO_CONTENT, HTTP_STATUS_RESET_CONTENT, HTTP_STATUS_NOT_MODIFIED)

# from them, the ones that end with their headers and do not have a length
HTTP_JSON_UNSIZED_STATUSES = (HTTP_STATUS_NO_CONTENT, HTTP_STATUS_NOT_MODIFIED)

# a message of the log of cerver has up to 4096 bytes, and the end of a traceback is what says the error
HTTP_JSON_TRACEBACK_SIZE = LOG_TRACEBACK_SIZE

# json.dumps () only keeps the encoder without options, with allow_nan it creates another one each time
HTTP_JSON_ENCODER = JSONEncoder (allow_nan=False)

TEXT_ENCODING = "utf-8"

CONTENT_TYPE_NAME = b"Content-Type"

class HttpJsonRun (threading.local):
	"""What happened with the function of the request of this thread, for who frees its Idempotency-Key.

	Attributes:
		started: True when the function of the application started: what rejects after it is one more thing that it did.
		rejected: True when a decorator of the package answered instead of it.
		answer: The HttpResult of that decorator, None when it sent its own response.
	"""

	started = False
	rejected = False
	answer = None

http_json_run = HttpJsonRun ()

def http_json_guard (handler: Callable) -> Callable:
	"""Marks the handler of a decorator that can reject a request before its function, functools.wraps copies the mark."""
	handler.http_guard = True

	return handler

def http_json_starts (function: Callable) -> None:
	"""A decorator that can reject let a request in: without another one below it, the function of the application starts."""
	if (not getattr (function, "http_guard", False)):
		http_json_run.started = True

		# what was rejected before is not the answer of a function that runs
		http_json_run.rejected = False
		http_json_run.answer = None

def http_json_reject (answer: Any = None) -> None:
	"""A decorator answers instead of its function; inside a function that already started it says nothing of it."""
	if (not http_json_run.started):
		http_json_run.rejected = True
		http_json_run.answer = answer

class HttpResult:
	"""What a handler answers when its data is not enough: its status and its headers.

	Attributes:
		data: The data, encoded as the body. It is not sent with a status that has no body, like 204.
		status: An HTTP_STATUS_* value.
		headers: The headers by their name; a value is a str, bytes, an int, or a list of them to repeat the header.
		fields: The (name, value) of the headers that were answered, as bytes; None until its response is created.
		body: The bytes of the body that was answered, None until its response is created.
	"""

	def __init__ (self, data: Any = None, status: int = HTTP_STATUS_OK, headers: dict | None = None):
		self.data = data
		self.status = status
		self.headers = headers
		self.fields = None
		self.body = None

class HttpError (Exception):
	"""An error that a handler answers from any depth: its status, its body and its headers.

	Attributes:
		result: The HttpResult that is answered.
	"""

	def __init__ (self, status: int, data: Any = None, headers: dict | None = None):
		super ().__init__ (status, data)
		self.result = HttpResult (data, status, headers)

def http_json_encode (data: Any) -> str:
	"""Encodes a value as JSON, NaN and the infinities are a ValueError because JSON does not have them."""
	return HTTP_JSON_ENCODER.encode (data)

def http_json_log_error (request: int, error: BaseException) -> None:
	"""Writes the traceback of the exception of a handler to the log of cerver.

	Args:
		request: The HttpRequest.
		error: The exception.
	"""
	cerver_log_traceback (error, b"A handler failed:")

def http_json_is_responded (http_receive: int) -> bool:
	"""Returns if some bytes of the response to a request were already sent.

	Args:
		http_receive: The HttpReceive of the request.
	"""
	return http_receive_get_stage (http_receive) == HTTP_STAGE_RESPONSE

def http_json_response (status: int, fields: list, body: bytes) -> int:
	"""Creates the response of a body that is already encoded.

	Args:
		status: An HTTP_STATUS_* value.
		fields: The headers, from http_response_fields ().
		body: The bytes of the body, it is not sent with a status that has none.

	Returns:
		The HttpResponse.

	Raises:
		ValueError: If a header can not be sent.
		RuntimeError: If cerver could not create it.
	"""
	is_empty = status in HTTP_JSON_EMPTY_STATUSES
	if (is_empty):
		body = b""

	response = http_response_create (status, None if (is_empty) else body, len (body))
	if (not response):
		raise RuntimeError ("The response could not be created")

	try:
		http_response_fields_add (response, fields, is_new=True)

		if ((not is_empty) and (not http_response_fields_have (fields, CONTENT_TYPE_NAME))):
			http_response_add_content_type_header (response, HTTP_CONTENT_TYPE_JSON)

		if (status not in HTTP_JSON_UNSIZED_STATUSES):
			http_response_add_content_length_header (response, len (body))

	except BaseException:
		http_response_delete (response)
		raise

	return response

class HttpJson:
	"""A decorator of the handlers that return their data, and how it is answered.

	Example:
		@api.get ("/:id<objectid>")
		@http_json
		def item_info (http_receive, request):
			item = items.get (http_request_get_param_value (request, "id"))
			if (item is None):
				raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

			return item

	A handler returns its data (None is a null with 200), an HttpResult, or HTTP_JSON_RESPONDED when it sent its own
	response; without it, a response of its own that could not be sent counts as a null. Each request is answered once: any
	exception that is not an HttpError answers 500 with a fixed body, and nothing is added to a response that was already
	sent.

	A handler that reads its body by pieces leaves the OSError of http_request_body_stream () to cerver, that
	answers it with a 413, a 408 or a 400, or with nothing when the client left or the cerver stops. Any other
	OSError of such a handler gets the 500 of cerver, and not the fixed body.

	An async handler works the same: its request waits without a thread of cerver while its coroutine runs in the loop
	of the process (HttpAsync), and what it returned is encoded and sent in another thread. It is decided by what the
	handler returns, so any decorator can be between them. When its client left, its time ended or the cerver stops, the
	coroutine is cancelled and nothing is sent; after gets an HttpAsyncAbandoned as its exception, and on_error too
	unless it was only the client that left.
	"""

	def __init__ (
		self, encode: Callable [[Any], str | bytes] = http_json_encode,
		on_error: Callable | None = None, after: Callable | None = None, once: Any = None
	):
		"""Configures how the handlers are answered.

		Args:
			encode: Returns the body of the data.
			on_error: Called with (request, exception) for an exception that is not an HttpError, before the response is
				sent, and for any one after its first bytes; http_json_log_error () by default.
			after: Called with (request, result, exception, seconds) once the response was sent, or before cerver
				answers how a body ended, in the thread of the request. The result is the HttpResult that was
				answered, None if the handler sent its own response or if cerver answers how its body ended. In a route
				with timeout_answer, a handler that ended late also gives its result here, and its client got a 503.
			once: An HttpIdempotency: a request that is sent again with the same Idempotency-Key gets the response of
				the first one, and its handler does not run again.
		"""
		self.encode = encode
		self.on_error = on_error or http_json_log_error
		self.after = after
		self.once = once

	def __call__ (self, function: Callable) -> Callable:
		"""Returns the handler of a function that returns its data.

		Args:
			function: A Python function (http_receive, request).

		Returns:
			The handler, for the decorators of a group.

		Raises:
			TypeError: If the function is already the handler of a route, or if there is a once and it is async or has a
				signature.
		"""
		if (isinstance (function, HttpHandler)):
			raise TypeError ("The decorator of the JSON goes below the one of the route")

		# the handler of a function that says that it is async gets pointers that stop working when its request ends
		is_declared = http_async_is_declared (function)

		# only the function itself: one that awaits another one by its own means, and keeps its name, is not async
		if ((self.once is not None) and (inspect.iscoroutinefunction (function))):
			raise TypeError ("A handler that runs once for each Idempotency-Key can not be async")

		# a response that was kept would be answered before the signature is checked
		if ((self.once is not None) and getattr (function, "http_signed", False)):
			raise TypeError ("With once, the decorator of the signature goes above the one of the JSON")

		@functools.wraps (function)
		def handler (http_receive: int, request: int) -> None:
			start = time.monotonic ()

			if (self.once is not None):
				# its handlers are not async: the key is kept around the whole call, in this thread
				response, result, error = self.once.run (self, function, http_receive, request)
				self.reply (http_receive, request, response, result, error, start)
				return

			pending = None

			if (is_declared):
				pending = HttpAsyncPending (http_receive, request)
				value, error = self.attempt (function, pending.receive_pointer, pending.request_pointer)

			else:
				value, error = self.attempt (function, http_receive, request)

			if ((error is None) and http_async_is_awaitable (value)):
				http_async.defer (pending or HttpAsyncPending (http_receive, request), value, self.finish)

			else:
				if (pending is not None):
					pending.end ()

				self.answer (http_receive, request, value, error, start)

		# the decorator of the route does not defer it again
		setattr (handler, HTTP_ASYNC_HANDLED, True)

		# who adds the route and the schemas of the function know that it has who answers
		handler.http_json = self

		return handler

	def answer (self, http_receive: int, request: int, value: Any, error: BaseException | None, start: float) -> None:
		"""Sends the response of what a handler returned or raised, and calls after."""
		response, result, error = self.respond (http_receive, request, value, error)

		self.reply (http_receive, request, response, result, error, start)

	def reply (
		self, http_receive: int, request: int, response: int | None, result: HttpResult | None,
		error: BaseException | None, start: float
	) -> None:
		"""Sends a response that was already created, and calls after."""
		if (response):
			# cerver takes care of a client that is gone, or of a request that is left without a response
			http_response_send (response, http_receive)
			http_response_delete (response)

		if (self.after is not None):
			self.guard (self.after, request, result, error, time.monotonic () - start)

	def finish (self, pending: HttpAsyncPending, value: Any, error: BaseException | None) -> None:
		"""Answers the request of an async handler with what its coroutine returned or raised, in a thread of the pool
		of the loop; the request is completed when it returns."""
		http_receive, request = pending.http_receive, pending.request

		if (isinstance (error, HttpAsyncAbandoned)):
			# cerver already answered or cut its client: nothing is sent
			if (error.reason != HTTP_DEFERRED_ABANDON_CLIENT):
				self.guard (self.on_error, request, error)

			if (self.after is not None):
				self.guard (self.after, request, None, error, time.monotonic () - pending.start)

		else:
			if (isinstance (error, HttpAsyncStopped)):
				# its client still waits
				value, error = HttpResult (HTTP_ASYNC_BUSY_ERROR, HTTP_STATUS_SERVICE_UNAVAILABLE), None

			elif (isinstance (error, HttpError) and (not http_json_is_responded (http_receive))):
				value, error = error.result, None

			self.answer (http_receive, request, value, error, pending.start)

	def call (self, function: Callable, http_receive: int, request: int) -> tuple:
		"""Calls a handler and creates its response.

		Returns:
			The HttpResponse and its HttpResult, both None when the handler already answered or cerver will, and the exception.
		"""
		value, error = self.attempt (function, http_receive, request)

		return self.respond (http_receive, request, value, error)

	def attempt (self, function: Callable, http_receive: Any, request: Any) -> tuple:
		"""Calls a handler.

		Returns:
			What it returned and None, or None and its exception.
		"""
		value, error = None, None

		# also a SystemExit: ctypes ignores it, and the request would not have its response
		try:
			value = self.value (function, http_receive, request)

			# what would be kept is not what the handler returns
			data = value.data if (isinstance (value, HttpResult)) else value
			if ((self.once is not None) and (inspect.isawaitable (data))):
				# it will never run
				http_async_discard (data)
				raise TypeError ("A handler that runs once for each Idempotency-Key returned what has to be awaited")

		except BaseException as exception:
			error = exception

		return value, error

	def respond (self, http_receive: int, request: int, value: Any, error: BaseException | None) -> tuple:
		"""Creates the response of what a handler returned or raised.

		Returns:
			The HttpResponse and its HttpResult, both None when the handler already answered or cerver will, and the exception.
		"""
		response, result = None, None

		if (error is None):
			try:
				if ((value is not HTTP_JSON_RESPONDED) and (not http_json_is_responded (http_receive))):
					result = value if (isinstance (value, HttpResult)) else HttpResult (value)
					response = self.response (result)

			except BaseException as exception:
				error = exception

		if (error is not None):
			exception = error
			result = None

			self.guard (self.on_error, request, exception)

			# cerver knows how the body ended and answers it, after a handler that sent nothing
			is_of_cerver = isinstance (exception, OSError) and http_request_body_is_streaming (request)

			if ((not is_of_cerver) and (not http_json_is_responded (http_receive))):
				result = HttpResult (HTTP_JSON_SERVER_ERROR, HTTP_STATUS_INTERNAL_SERVER_ERROR)
				response = HttpJson.response (http_json, result)

		return response, result, error

	def value (self, function: Callable, http_receive: int, request: int) -> Any:
		"""Returns what a handler returned, or the result of the HttpError that it raised before its response."""
		try:
			result = function (http_receive, request)

		except HttpError as error:
			# its status can not be sent anymore, so it is one more exception for the log
			if (http_json_is_responded (http_receive)):
				raise

			result = error.result

		return result

	def response (self, result: HttpResult) -> int:
		"""Creates the response of a result, everything that can fail does it before anything is sent.

		Args:
			result: The HttpResult.

		Returns:
			The HttpResponse.

		Raises:
			ValueError: If the status or a header can not be sent.
			RuntimeError: If cerver could not create it.
		"""
		if (not (HTTP_JSON_STATUS_MIN <= result.status <= HTTP_JSON_STATUS_MAX)):
			raise ValueError (f"{result.status} is not the status of a response")

		fields = http_response_fields (result.headers)
		body = b"" if (result.status in HTTP_JSON_EMPTY_STATUSES) else lib_c_string (self.encode (result.data))

		# what is answered, for who keeps it to answer it again
		result.fields = fields
		result.body = body

		return http_json_response (result.status, fields, body)

	def guard (self, function: Callable, *arguments: Any) -> None:
		"""Calls a function of the application, its exceptions are only logged: the request goes on."""
		try:
			function (*arguments)

		except BaseException as error:
			http_json_log_error (0, error)

http_json = HttpJson ()
