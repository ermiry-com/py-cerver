"""Requests that never run twice: a client that sends a request again with the same Idempotency-Key gets the response
of the first one, and its handler does not run again.

The first request reserves its key, and when it ends its response is kept; the reservation ends by itself if the
process dies in the middle. So it is not "exactly once": a handler that died after it wrote to the database runs again
with the retry, and what can not be twice needs a unique index too.

The responses that are kept can have data of people, they stay in the store for their ttl.
"""

import base64
import hashlib
import json
import secrets
import threading
import time

from typing import Any, Callable

from ..lib import lib_text
from ..types.string import string_bytes

from .headers import HTTP_HEADER_CONTENT_LENGTH
from .multipart import http_multi_part_get_name, http_multi_part_get_saved_filename
from .multipart import http_multi_part_get_value, http_multi_part_is_file
from .requests.body import http_request_body_is_streaming, http_request_get_body
from .requests.getters import http_request_get_method
from .requests.methods import http_request_method_to_string
from .requests.multipart import http_request_multi_parts
from .requests.values import http_request_content_type_is_multi_part, http_request_get_custom_header_string
from .requests.values import http_request_get_header_string, http_request_get_query_string, http_request_get_url_string
from .results import HttpResult, http_json_encode, http_json_is_responded, http_json_log_error
from .results import http_json_response, http_json_run, http_json_starts
from .status import HTTP_STATUS_ALREADY_REPORTED, HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_CONFLICT
from .status import HTTP_STATUS_FORBIDDEN, HTTP_STATUS_INTERNAL_SERVER_ERROR, HTTP_STATUS_SERVICE_UNAVAILABLE
from .status import HTTP_STATUS_UNPROCESSABLE_ENTITY

__all__ = [
	"HTTP_IDEMPOTENCY_HEADER", "HTTP_IDEMPOTENCY_TTL", "HTTP_IDEMPOTENCY_RESERVE_SECONDS",
	"HTTP_IDEMPOTENCY_MAX_SIZE", "HTTP_IDEMPOTENCY_KEY_SIZE", "HTTP_IDEMPOTENCY_PREFIX",
	"HTTP_IDEMPOTENCY_KEY_REQUIRED", "HTTP_IDEMPOTENCY_SCOPE_REQUIRED", "HTTP_IDEMPOTENCY_RUNNING",
	"HTTP_IDEMPOTENCY_OTHER_REQUEST", "HTTP_IDEMPOTENCY_UNAVAILABLE",
	"HttpIdempotencyStore", "HttpIdempotencyMemoryStore", "HttpIdempotencyRedisStore",
	"HttpIdempotency", "http_idempotency_fingerprint"
]

HTTP_IDEMPOTENCY_HEADER = "Idempotency-Key"

# how long a response is kept, in seconds
HTTP_IDEMPOTENCY_TTL = 86400

# how long a key is reserved while its handler runs, in seconds: more than what the handler can take
HTTP_IDEMPOTENCY_RESERVE_SECONDS = 300

# a bigger response is not kept, only that it ended
HTTP_IDEMPOTENCY_MAX_SIZE = 256 << 10

# the longest key of a client
HTTP_IDEMPOTENCY_KEY_SIZE = 255

# what the keys of the store start with
HTTP_IDEMPOTENCY_PREFIX = "cerver:once:"

# the bodies of what is answered without running the handler
HTTP_IDEMPOTENCY_KEY_REQUIRED = {"error": "The Idempotency-Key header is required!"}
HTTP_IDEMPOTENCY_SCOPE_REQUIRED = {"error": "Forbidden!"}
HTTP_IDEMPOTENCY_RUNNING = {"error": "The first request with this key is still running!"}
HTTP_IDEMPOTENCY_OTHER_REQUEST = {"error": "This key was already used with another request!"}
HTTP_IDEMPOTENCY_UNAVAILABLE = {"error": "Service unavailable!"}

STATE_PENDING = "pending"
STATE_DONE = "done"

HEADER_RETRY_AFTER = "Retry-After"

# the status from which a response is not kept and its key is released
SERVER_ERROR_STATUS = 500

MILLISECONDS = 1000

PART_FILE = "file"
PART_VALUE = "value"

READ_SIZE = 1 << 20

# how many times the response of a handler that ran is tried to be kept
COMPLETE_ATTEMPTS = 2

TEXT_ENCODING = "utf-8"

# a header is bytes of any value
HEADER_ENCODING = "latin-1"

# sets the value of a key only if it still has the one of who reserved it; it is also set when it already has the new
# one, because the reply of the first time was lost
REDIS_COMPLETE = """
local current = redis.call ('GET', KEYS[1])
if current == ARGV[1] then
	redis.call ('SET', KEYS[1], ARGV[2], 'PX', ARGV[3])
	return 1
end
if current == ARGV[2] then
	return 1
end
return 0
"""

# deletes a key only if it still has the value of who reserved it
REDIS_RELEASE = """
if redis.call ('GET', KEYS[1]) == ARGV[1] then
	return redis.call ('DEL', KEYS[1])
end
return 0
"""

class HttpIdempotencyStore:
	"""Where the keys are kept: three operations of one key each, nothing goes through the keys.

	A store that can not answer raises any exception, and the request is answered with a 503.
	"""

	def reserve (self, key: str, value: bytes, seconds: float) -> bytes | None:
		"""Sets the value of a key only if it has none.

		Args:
			key: The key.
			value: The value of the reservation.
			seconds: How long it lives.

		Returns:
			None when it was reserved, the value that the key already had when it was not.
		"""
		raise NotImplementedError

	def complete (self, key: str, reserved: bytes, value: bytes, seconds: float) -> bool:
		"""Changes the value of a key only if it still has the one of its reservation.

		Args:
			key: The key.
			reserved: The value that reserve () set.
			value: The new value.
			seconds: How long it lives.

		Returns:
			False when the reservation is not there anymore, the value was not set.
		"""
		raise NotImplementedError

	def release (self, key: str, reserved: bytes) -> bool:
		"""Deletes a key only if it still has the value of its reservation.

		Args:
			key: The key.
			reserved: The value that reserve () set.

		Returns:
			False when the reservation is not there anymore.
		"""
		raise NotImplementedError

class HttpIdempotencyMemoryStore (HttpIdempotencyStore):
	"""A store in the memory of the process, for the tests: it is not shared with other processes and it only forgets
	a key when it is asked for again.
	"""

	def __init__ (self):
		self.lock = threading.Lock ()
		self.values = {}

	def current (self, key: str) -> bytes | None:
		"""Returns the value of a key that has not ended, with the lock taken."""
		result = None

		found = self.values.get (key)
		if (found is not None):
			if (found[1] > time.monotonic ()):
				result = found[0]

			else:
				del self.values[key]

		return result

	def reserve (self, key: str, value: bytes, seconds: float) -> bytes | None:
		with self.lock:
			result = self.current (key)
			if (result is None):
				self.values[key] = (value, time.monotonic () + seconds)

		return result

	def complete (self, key: str, reserved: bytes, value: bytes, seconds: float) -> bool:
		with self.lock:
			current = self.current (key)

			result = current in (reserved, value)
			if (current == reserved):
				self.values[key] = (value, time.monotonic () + seconds)

		return result

	def release (self, key: str, reserved: bytes) -> bool:
		with self.lock:
			result = self.current (key) == reserved
			if (result):
				del self.values[key]

		return result

class HttpIdempotencyRedisStore (HttpIdempotencyStore):
	"""A store in Redis, with commands of one key: SET NX PX, GET, and two short scripts that compare who reserved.

	Example:
		store = HttpIdempotencyRedisStore (redis.Redis (host="redis", socket_timeout=1))

	Attributes:
		client: The client of Redis, of the application: pycerver does not import redis.
	"""

	def __init__ (self, client: Any):
		"""Keeps the client.

		Args:
			client: A redis.Redis, or what has its set (), get () and eval (). Give it a socket_timeout: without one, a
				Redis that does not answer holds the request.
		"""
		self.client = client

	def reserve (self, key: str, value: bytes, seconds: float) -> bytes | None:
		result = None

		# the key can end between both commands: then it is free, and it is reserved in the second round
		for _ in range (2):
			if (self.client.set (key, value, nx=True, px=max (1, int (seconds * MILLISECONDS)))):
				result = None
				break

			result = self.client.get (key)
			if (result is not None):
				result = result.encode (TEXT_ENCODING) if (isinstance (result, str)) else bytes (result)

				# a SET that was sent twice finds its own value: the reservation is of who asks
				if (result == value):
					result = None

				break

		else:
			raise RuntimeError ("The key could not be reserved nor read")

		return result

	def complete (self, key: str, reserved: bytes, value: bytes, seconds: float) -> bool:
		return bool (self.client.eval (REDIS_COMPLETE, 1, key, reserved, value, max (1, int (seconds * MILLISECONDS))))

	def release (self, key: str, reserved: bytes) -> bool:
		return bool (self.client.eval (REDIS_RELEASE, 1, key, reserved))

def http_idempotency_hash (*parts: bytes | str | None) -> str:
	"""Returns the SHA-256 of some parts, each one after its length: two different lists never give the same one."""
	digest = hashlib.sha256 ()

	for part in parts:
		value = (part or b"")
		value = value.encode (TEXT_ENCODING) if (isinstance (value, str)) else value
		digest.update (str (len (value)).encode (TEXT_ENCODING) + b":" + value)

	return digest.hexdigest ()

def http_idempotency_file_hash (filename: bytes | None) -> str:
	"""Returns the SHA-256 of a saved file, of nothing for a part without a file.

	Raises:
		OSError: If the file can not be read, two uploads could not be told apart.
	"""
	digest = hashlib.sha256 ()

	if (filename):
		with open (filename, "rb") as file:
			while (piece := file.read (READ_SIZE)):
				digest.update (piece)

	return digest.hexdigest ()

def http_idempotency_parts (request: int) -> list:
	"""Returns what tells an upload from another: the name and the value of each part, and the hash of each file."""
	result = []

	for part in http_request_multi_parts (request):
		result.append (string_bytes (http_multi_part_get_name (part)))

		# a file is never the same as a value that is its hash
		if (http_multi_part_is_file (part)):
			result += [PART_FILE, http_idempotency_file_hash (http_multi_part_get_saved_filename (part))]

		else:
			result += [PART_VALUE, http_multi_part_get_value (part)]

	return result

def http_idempotency_method (request: int) -> str:
	"""Returns the name of the method of a request."""
	return lib_text (http_request_method_to_string (http_request_get_method (request))) or ""

def http_idempotency_fingerprint (request: int) -> str:
	"""Returns the fingerprint of a request: the same key with another one is not the same request.

	It is made of its method, its path, its query and its body; of an upload, of the names and the values of its parts
	and of the SHA-256 of each saved file. A body that is read by pieces did not arrive yet, nor its parts: only its
	Content-Length is used, so two bodies of the same length, or two without it, are not told apart.

	Args:
		request: The HttpRequest.
	"""
	parts = [
		http_idempotency_method (request), http_request_get_url_string (request), http_request_get_query_string (request)
	]

	if (http_request_body_is_streaming (request)):
		parts.append (http_request_get_header_string (request, HTTP_HEADER_CONTENT_LENGTH))

	elif (http_request_content_type_is_multi_part (request)):
		parts += http_idempotency_parts (request)

	else:
		parts.append (string_bytes (http_request_get_body (request)))

	return http_idempotency_hash (*parts)

class HttpIdempotency:
	"""What makes the handlers of an HttpJson run once for each Idempotency-Key.

	Example:
		once = HttpIdempotency (store, scope=request_user, ttl=86400)

		@api.post ("/")
		@HttpJson (once=once)
		def item_create (http_receive, request): ...

	The repeated request gets the same status, headers and body, without running the handler. While the first one is
	still running it gets a 409 with Retry-After; with the same key and another request, a 422. A response of 500 or
	more is not kept and its key is free again; one of 400 to 499 that the handler answers is kept. Of a response of
	more than max_size, or one that the handler sent by itself, with any status, only that it ended is kept: the
	repeated one gets a 208 without a body.

	A request that is rejected before its handler does not use its key: by the authentication, a middleware, a limiter
	or the size of its body, that are before all this, and by a schema or a signature. What a decorator below the
	HttpJson checks is checked after the key: the one of a signature goes above it, so a request without a good one
	never gets the response that was kept. What a decorator of the application below it answers, also when it only
	changes the error of a schema, is of the handler, and so is what is rejected in another thread. One that works and
	lets the error of a schema go on works again when the request is repeated: it goes below the schema. A
	handler that reads its body by pieces runs again when the first one was too big. When the store can not free a key,
	its reservation ends by itself.

	Attributes:
		store: The HttpIdempotencyStore.
		scope: Returns who a request is of.
		ttl: How long a response is kept, in seconds.
		reserve_seconds: How long a key is reserved while its handler runs.
		required: False to run a request without a key as if there was no protection.
		max_size: The biggest body that is kept, in bytes.
		unprotected: True to run the handler when the store does not answer.
		header: The name of the header of the key.
		prefix: What the keys of the store start with.
	"""

	def __init__ (
		self, store: HttpIdempotencyStore, scope: Callable [[int], str | None],
		ttl: float = HTTP_IDEMPOTENCY_TTL, reserve_seconds: float = HTTP_IDEMPOTENCY_RESERVE_SECONDS,
		required: bool = True, max_size: int = HTTP_IDEMPOTENCY_MAX_SIZE, unprotected: bool = False,
		header: str = HTTP_IDEMPOTENCY_HEADER, prefix: str = HTTP_IDEMPOTENCY_PREFIX
	):
		"""Configures the protection.

		Args:
			store: Where the keys are kept.
			scope: A function that gets the HttpRequest and returns who it is of, like the id of its user or of its
				organization. It goes inside the key that is kept: without it, a client could get the response of
				another. A request for which it returns None is rejected with a 403.
			ttl: How long a response is kept, in seconds.
			reserve_seconds: How long a key is reserved while its handler runs, more than what the handler can take:
				when it ends before the handler, a repeated request runs it again.
			required: False to run a request without a key as if there was no protection, it is a 400 otherwise.
			max_size: The biggest body that is kept, in bytes.
			unprotected: True to run the handler when the store does not answer, it is a 503 otherwise.
			header: The name of the header of the key.
			prefix: What the keys of the store start with.

		Raises:
			TypeError: If the scope is not a function.
		"""
		if (not callable (scope)):
			raise TypeError ("The scope of the keys is a function of the request")

		self.store = store
		self.scope = scope
		self.ttl = ttl
		self.reserve_seconds = reserve_seconds
		self.required = required
		self.max_size = max_size
		self.unprotected = unprotected
		self.header = header
		self.prefix = prefix

	def key (self, request: int, scope: str, client_key: str) -> str:
		"""Returns the key of the store: of who the request is, its method, its path and the key of the client."""
		return self.prefix + http_idempotency_hash (
			scope, http_idempotency_method (request), http_request_get_url_string (request), client_key
		)

	def answer (self, status: int, data: Any, headers: dict | None = None) -> tuple:
		"""Returns the response of a request whose handler does not run."""
		result = HttpResult (data, status, headers)

		result.fields = [
			(name.encode (HEADER_ENCODING), str (value).encode (HEADER_ENCODING)) for name, value in (headers or {}).items ()
		]
		result.body = http_json_encode (data).encode (TEXT_ENCODING)

		return http_json_response (status, result.fields, result.body), result, None

	def repeated (self, found: bytes, fingerprint: str) -> tuple:
		"""Returns the response of a request whose key was already there."""
		result = None

		record = json.loads (found)

		if (record["fingerprint"] != fingerprint):
			result = self.answer (HTTP_STATUS_UNPROCESSABLE_ENTITY, HTTP_IDEMPOTENCY_OTHER_REQUEST)

		elif (record["state"] == STATE_PENDING):
			result = self.answer (HTTP_STATUS_CONFLICT, HTTP_IDEMPOTENCY_RUNNING, {HEADER_RETRY_AFTER: 1})

		elif (record["body"] is None):
			# it ended, and what it answered was not kept
			response = http_json_response (HTTP_STATUS_ALREADY_REPORTED, [], b"")
			result = (response, HttpResult (None, HTTP_STATUS_ALREADY_REPORTED), None)

		else:
			fields = [(name.encode (HEADER_ENCODING), value.encode (HEADER_ENCODING)) for name, value in record["headers"]]
			body = base64.b64decode (record["body"])

			answered = HttpResult (None, record["status"])
			answered.fields = fields
			answered.body = body

			result = (http_json_response (record["status"], fields, body), answered, None)

		return result

	def reservation (self, fingerprint: str) -> bytes:
		"""Returns the value that reserves a key: only who has it can keep the response of its request."""
		return json.dumps ({
			"state": STATE_PENDING, "fingerprint": fingerprint, "owner": secrets.token_hex (16)
		}).encode (TEXT_ENCODING)

	def record (self, fingerprint: str, result: HttpResult | None, reserved: bytes) -> bytes:
		"""Returns what is kept of a request that ended: its response, or only that it ended.

		It has who reserved it, so the same response of another run of the request is not taken as this one.
		"""
		record = {
			"state": STATE_DONE, "fingerprint": fingerprint, "owner": json.loads (reserved)["owner"],
			"status": None, "headers": [], "body": None
		}

		if ((result is not None) and (result.body is not None) and (len (result.body) <= self.max_size)):
			record["status"] = result.status
			record["headers"] = [
				[name.decode (HEADER_ENCODING), value.decode (HEADER_ENCODING)] for name, value in (result.fields or [])
			]
			record["body"] = base64.b64encode (result.body).decode (TEXT_ENCODING)

		return json.dumps (record).encode (TEXT_ENCODING)

	def keep (self, key: str, reserved: bytes, value: bytes) -> None:
		"""Keeps what a handler that ran answered, a store that fails once is asked again.

		Raises:
			RuntimeError: If the reservation was not there anymore.
			Exception: What the store raised the last time.
		"""
		for attempt in range (COMPLETE_ATTEMPTS):
			try:
				if (not self.store.complete (key, reserved, value, self.ttl)):
					raise RuntimeError ("The reservation of the key ended before its handler, it can have run twice")

				break

			except RuntimeError:
				raise

			except Exception:
				if (attempt == (COMPLETE_ATTEMPTS - 1)):
					raise

	def finish (self, reservation: tuple, http_receive: int, response: Any, result: Any, error: Any) -> None:
		"""Keeps the response of the handler that ran, or frees its key when it must be able to run again.

		It is called once with what HttpJson.call () returned, before the response is sent.

		Args:
			reservation: What begin () returned for the request.
			http_receive: The HttpReceive.
			response: The response of the handler, None when it sent its own or when cerver will answer.
			result: Its HttpResult.
			error: Its exception.
		"""
		key, reserved, fingerprint = reservation

		failed = (result is not None) and (result.status >= SERVER_ERROR_STATUS)

		# the handler raised and nothing was answered nor will be by it: cerver answers how its body ended. A handler
		# that said that it answered did run, also when its client was gone and no byte left
		unanswered = (
			(response is None) and (result is None) and (error is not None) and
			(not http_json_is_responded (http_receive))
		)

		try:
			if (failed or unanswered):
				self.store.release (key, reserved)

			else:
				self.keep (key, reserved, self.record (fingerprint, result, reserved))

		except Exception as store_error:
			http_json_log_error (0, store_error)

	def abandon (self, reservation: tuple) -> None:
		"""Frees the key of a request whose handler will have no response, so it can run again.

		Args:
			reservation: What begin () returned for the request.
		"""
		try:
			self.store.release (reservation[0], reservation[1])

		except Exception as store_error:
			http_json_log_error (0, store_error)

	def run (self, http_json: Any, function: Callable, http_receive: int, request: int) -> tuple:
		"""Calls a handler once for the key of its request, for HttpJson.

		Args:
			http_json: The HttpJson of the handler.
			function: The function of the application.
			http_receive: The HttpReceive.
			request: The HttpRequest.

		Returns:
			What HttpJson.call () returns: the compiled response, its HttpResult and the exception.
		"""
		result = None

		try:
			answer, reservation = self.begin (request)

		# what the protection itself could not do is one more error of the server
		except Exception as error:
			http_json_log_error (request, error)
			response, answered, _ = self.answer (HTTP_STATUS_INTERNAL_SERVER_ERROR, {"error": "Internal error!"})
			answer, reservation = (response, answered, error), None

		if (answer is not None):
			result = answer

		elif (reservation is None):
			result = http_json.call (function, http_receive, request)

		else:
			# a handler that calls another protected one goes on with its own values
			before = http_json_run.started, http_json_run.rejected, http_json_run.answer

			http_json_run.started, http_json_run.rejected, http_json_run.answer = False, False, None
			http_json_starts (function)

			# also if the call raises what it does not catch, the key does not stay reserved
			try:
				result = http_json.call (function, http_receive, request)

				# who changed the answer of a decorator that rejected did something: it is one more handler
				rejected = http_json_run.rejected and (result[1] is http_json_run.answer)

			except BaseException:
				self.abandon (reservation)
				raise

			finally:
				http_json_run.started, http_json_run.rejected, http_json_run.answer = before

			# a request that a schema or a signature rejected did not run: its key is free again
			if (rejected):
				self.abandon (reservation)

			else:
				self.finish (reservation, http_receive, *result)

		return result

	def begin (self, request: int) -> tuple:
		"""Reserves the key of a request, before its handler.

		Args:
			request: The HttpRequest.

		Returns:
			The answer and the reservation. With an answer, what HttpJson.call () returns, the handler does not run.
			With a reservation it runs, and finish () or abandon () gets it after. Without both it runs unprotected.
		"""
		answer, reservation = None, None

		client_key = http_request_get_custom_header_string (request, self.header)

		if (not client_key):
			if (self.required):
				answer = self.answer (HTTP_STATUS_BAD_REQUEST, HTTP_IDEMPOTENCY_KEY_REQUIRED)

		elif (len (client_key) > HTTP_IDEMPOTENCY_KEY_SIZE):
			answer = self.answer (HTTP_STATUS_BAD_REQUEST, HTTP_IDEMPOTENCY_KEY_REQUIRED)

		else:
			scope = self.scope (request)

			if ((scope is None) or (scope == "")):
				answer = self.answer (HTTP_STATUS_FORBIDDEN, HTTP_IDEMPOTENCY_SCOPE_REQUIRED)

			else:
				answer, reservation = self.reserve (request, str (scope), client_key)

		return answer, reservation

	def reserve (self, request: int, scope: str, client_key: str) -> tuple:
		"""Reserves the key of the store of a request, or returns the answer of what the key already has."""
		answer, reservation = None, None

		key = self.key (request, scope, client_key)
		fingerprint = http_idempotency_fingerprint (request)

		reserved = self.reservation (fingerprint)

		try:
			found = self.store.reserve (key, reserved, self.reserve_seconds)
			available = True

		except Exception as error:
			http_json_log_error (request, error)
			found = None
			available = False

			# the reservation can be there although its reply was lost: nothing ran, so it does not stay
			self.abandon ((key, reserved, fingerprint))

		if (not available):
			if (not self.unprotected):
				answer = self.answer (HTTP_STATUS_SERVICE_UNAVAILABLE, HTTP_IDEMPOTENCY_UNAVAILABLE)

		elif (found is not None):
			answer = self.repeated (found, fingerprint)

		else:
			reservation = (key, reserved, fingerprint)

		return answer, reservation
