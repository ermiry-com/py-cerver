"""Calls to other services that never wait forever: a total time for each call with its retries, retries only of what
can be repeated, and a breaker that answers at once while a service is down.

The time of a call is of all of it: the connection, the request, the headers and each piece of the body are read
against one clock, so a server that sends one byte from time to time ends with the others. It uses only the standard
library: it does not follow redirections and it reads no proxies nor passwords from the environment.
"""

import http.client
import io
import queue
import random
import re
import select
import socket
import ssl
import threading
import time

from json import dumps, loads
from typing import Any
from urllib.parse import urlencode, urlsplit

from .requests.values import http_request_get_custom_header_string, http_request_get_id_string

__all__ = [
	"SERVICE_RETRY_METHODS", "SERVICE_RETRY_STATUSES",
	"SERVICE_DEFAULT_CONNECTIONS", "SERVICE_DEFAULT_MAX_RESPONSE_SIZE",
	"SERVICE_DEFAULT_BREAKER_FAILURES", "SERVICE_DEFAULT_BREAKER_SECONDS",
	"SERVICE_DEFAULT_BACKOFF", "SERVICE_DEFAULT_MAX_BACKOFF",
	"ServiceError", "ServiceTimeout", "ServiceUnavailable", "ServiceResponseTooBig",
	"SERVICE_BREAKER_DENIED", "SERVICE_BREAKER_ALLOWED", "SERVICE_BREAKER_PROBE",
	"ServiceResponse", "ServiceBreaker", "ServiceClient", "service_deadline"
]

# the methods that can be sent again without a key, because twice is the same as once
SERVICE_RETRY_METHODS = ("GET", "HEAD", "PUT", "DELETE")

# the responses that say that the request did not reach who answers it
SERVICE_RETRY_STATUSES = (502, 503, 504)

# with a key: the first request is still running
SERVICE_CONFLICT_STATUS = 409

# how many connections of a client wait open for the next call
SERVICE_DEFAULT_CONNECTIONS = 8

# the biggest response that is read, in bytes
SERVICE_DEFAULT_MAX_RESPONSE_SIZE = 16 << 20

# how many calls in a row fail before the breaker opens, and for how long it answers at once, in seconds
SERVICE_DEFAULT_BREAKER_FAILURES = 5
SERVICE_DEFAULT_BREAKER_SECONDS = 10.0

# the wait before the first retry and the longest one, in seconds; each is a random time up to its limit
SERVICE_DEFAULT_BACKOFF = 0.1
SERVICE_DEFAULT_MAX_BACKOFF = 2.0

SERVICE_SCHEMES = {"http": 80, "https": 443}

SECURE_SCHEME = "https"

HEADER_REQUEST_ID = "X-Request-Id"
HEADER_TRACE = "traceparent"
HEADER_AUTHORIZATION = "Authorization"
HEADER_IDEMPOTENCY = "Idempotency-Key"
HEADER_CONTENT_TYPE = "Content-Type"
HEADER_RETRY_AFTER = "retry-after"
HEADER_CONNECTION = "connection"

CONNECTION_CLOSE = "close"

CONTENT_TYPE_JSON = "application/json"

READ_SIZE = 1 << 16

# a path is of the service: it starts with a slash, and it has no other address, query, fragment nor spaces
PATH_PATTERN = re.compile ("/(?!/)[!$%&-;=@-~]*", re.ASCII)

# the names and the values that a header can have: a line break would start another one
HEADER_NAME_PATTERN = re.compile ("[!#$%&'*+.^_`|~0-9A-Za-z-]+", re.ASCII)
METHOD_PATTERN = re.compile ("[A-Z][A-Z-]*", re.ASCII)

# the results of ServiceBreaker.allow (): no call, a call, and the call that tries while the breaker is open
SERVICE_BREAKER_DENIED = 0
SERVICE_BREAKER_ALLOWED = 1
SERVICE_BREAKER_PROBE = 2

# the first status of a response that ends a request
FINAL_STATUS = 200

HEADER_VALUE_PATTERN = re.compile ("[\\t\\x20-\\x7e\\x80-\\xff]*")

TEXT_ENCODING = "utf-8"

class ServiceError (Exception):
	"""A call to a service that ended without a response, also when there was one before its last retry."""

class ServiceTimeout (ServiceError):
	"""The time of the call ended, with its retries."""

class ServiceResponseTooBig (ServiceError):
	"""The service answered more than what the client reads. It is not a failure of the service, and it is not sent again."""

class ServiceUnavailable (ServiceError):
	"""The breaker of the service is open: it failed several times in a row and it is not called for a while."""

class ServiceResponse:
	"""The response of a service.

	Attributes:
		status: Its status.
		headers: Its headers by their name in lowercase.
		body: Its body.
	"""

	def __init__ (self, status: int, headers: dict, body: bytes):
		self.status = status
		self.headers = headers
		self.body = body

	def ok (self) -> bool:
		"""Returns if the status is a 2xx."""
		return 200 <= self.status < 300

	def text (self) -> str:
		"""Returns the body as text."""
		return self.body.decode (TEXT_ENCODING)

	def json (self) -> Any:
		"""Returns the value of the JSON of the body.

		Raises:
			ValueError: If it is not a JSON, also when it has more levels than what Python reads.
		"""
		try:
			result = loads (self.body)

		except RecursionError as error:
			raise ValueError ("The body has too many levels") from error

		return result

def service_header_is_valid (name: Any, value: Any) -> bool:
	"""Returns if a name and a value can be sent as a header: a text of latin-1 or an int, without line breaks."""
	result = False

	if (isinstance (name, str) and (HEADER_NAME_PATTERN.fullmatch (name) is not None)):
		if (isinstance (value, int) and (not isinstance (value, bool))):
			result = True

		elif (isinstance (value, str)):
			result = HEADER_VALUE_PATTERN.fullmatch (value) is not None

	return result

def service_deadline (seconds: float) -> float:
	"""Returns a deadline that several calls share, for the deadline of ServiceClient.request ().

	Args:
		seconds: The time that all of them have from now.
	"""
	return time.monotonic () + seconds

class ServiceReader (io.BufferedReader):
	"""The reader of a connection, the same one for all its responses: what arrived after one of them stays in it."""

	def close (self) -> None:
		# http.client closes the file of each response
		pass

	def read (self, size: int | None = -1) -> bytes:
		# http.client reads a chunk with the size that the service says, also one below zero: it would be the whole
		# connection, without the limit of the response
		if ((size is None) or (size < 0)):
			raise http.client.IncompleteRead (b"")

		return super ().read (size)

class ServiceSocket (io.RawIOBase):
	"""The bytes of a connection read against a deadline, whatever the pace of who sends them."""

	def __init__ (self, connection: socket.socket):
		super ().__init__ ()
		self.connection = connection
		self.deadline = None

		self.reader = ServiceReader (self, READ_SIZE)
		self.waits = True

	def readable (self) -> bool:
		return True

	def remaining (self) -> float:
		"""Returns the time that is left of the call.

		Raises:
			TimeoutError: If there is none.
		"""
		result = self.deadline - time.monotonic ()
		if (result <= 0):
			raise TimeoutError ("The time of the call ended")

		return result

	def readinto (self, buffer: Any) -> int | None:
		result = None

		if (self.waits):
			self.connection.settimeout (self.remaining ())
			result = self.connection.recv_into (buffer)

		else:
			# only what already arrived: None says that there is nothing now
			self.connection.settimeout (0)

			try:
				result = self.connection.recv_into (buffer)

			except (BlockingIOError, ssl.SSLWantReadError):
				pass

		return result

	def has_more (self) -> bool:
		"""Returns if bytes arrived after a response: they are of no request, the connection is not used again."""
		result = True

		self.waits = False

		try:
			result = bool (self.reader.peek (1))

		except (OSError, ValueError):
			pass

		finally:
			self.waits = True

		return result

	def sendall (self, data: Any) -> None:
		# piece by piece: the time of a sendall () of TLS is of each piece, not of all of them
		view = memoryview (data).cast ("B")
		while (len (view)):
			self.connection.settimeout (self.remaining ())
			view = view[self.connection.send (view):]

	def makefile (self, *arguments, **values) -> io.BufferedReader:
		return self.reader

	def close (self) -> None:
		# the response of http.client closes its file, the connection is closed with shutdown ()
		pass

	def is_quiet (self) -> bool:
		"""Returns if nothing arrived while the connection waited: what did is of no request, or its end."""
		result = False

		try:
			readable, _, _ = select.select ([self.connection], [], [], 0)
			pending = getattr (self.connection, "pending", None)

			result = (not readable) and ((pending is None) or (pending () == 0))

		except (OSError, ValueError):
			pass

		return result

	def shutdown (self) -> None:
		"""Closes the connection."""
		try:
			self.connection.close ()

		except OSError:
			pass

class ServiceConnection (http.client.HTTPConnection):
	"""A connection to a service, each of its reads and its writes has what is left of the time of its call."""

	def __init__ (self, host: str, port: int, context: ssl.SSLContext | None):
		super ().__init__ (host, port)
		self.context = context
		self.used = False

	def open (self, deadline: float, connect_timeout: float | None) -> None:
		"""Connects if it is not connected, and gives the deadline of the call to the connection."""
		if (self.sock is None):
			remaining = deadline - time.monotonic ()
			if (remaining <= 0):
				raise TimeoutError ("The time of the call ended")

			timeout = remaining if (connect_timeout is None) else min (remaining, connect_timeout)

			connection = socket.create_connection ((self.host, self.port), timeout)
			connection.setsockopt (socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

			if (self.context is not None):
				# the handshake is part of the connection
				left = max (deadline - time.monotonic (), 0.001)
				connection.settimeout (left if (connect_timeout is None) else min (left, connect_timeout))

				try:
					connection = self.context.wrap_socket (connection, server_hostname=self.host)

				except BaseException:
					connection.close ()
					raise

			self.sock = ServiceSocket (connection)
			self.used = False

		self.sock.deadline = deadline

	def connect (self) -> None:
		raise http.client.NotConnected ("A connection of a service is opened with its deadline")

	def shutdown (self) -> None:
		"""Closes the connection. close () only lets it go: http.client calls it before it reads a body that ends
		with its connection.
		"""
		connection = self.sock

		self.close ()

		if (connection is not None):
			connection.shutdown ()

class ServiceBreaker:
	"""The breaker of a service: after several failures in a row it is not called for a while, and then one call tries.

	A failure is a call without a response, also one whose time ended while it waited for the service, or a 502, 503
	or 504. A time that is too short for a service that works opens it too.

	Attributes:
		failures: How many calls in a row open it, 0 for a breaker that never opens.
		seconds: For how long it stays open.
	"""

	def __init__ (
		self, failures: int = SERVICE_DEFAULT_BREAKER_FAILURES, seconds: float = SERVICE_DEFAULT_BREAKER_SECONDS
	):
		self.failures = failures
		self.seconds = seconds

		self.lock = threading.Lock ()
		self.count = 0
		self.opened = None
		self.trying = False

	def allow (self) -> int:
		"""Returns if a call can be made now.

		Returns:
			SERVICE_BREAKER_DENIED (0), SERVICE_BREAKER_ALLOWED when it is closed, or SERVICE_BREAKER_PROBE for the one
			call that tries after its time. The result is given back to success () or failure ().
		"""
		result = SERVICE_BREAKER_ALLOWED

		with self.lock:
			if (self.opened is not None):
				result = SERVICE_BREAKER_DENIED

				if ((not self.trying) and ((time.monotonic () - self.opened) >= self.seconds)):
					self.trying = True
					result = SERVICE_BREAKER_PROBE

		return result

	def denies (self, moment: float) -> bool:
		"""Returns if it will still be open at a moment, without taking the turn of the one call that tries.

		Args:
			moment: A moment of time.monotonic ().
		"""
		with self.lock:
			return (self.opened is not None) and ((moment - self.opened) < self.seconds)

	def success (self, allowed: int = SERVICE_BREAKER_ALLOWED) -> None:
		"""A call got its response: the breaker closes, unless it opened after that call started.

		Args:
			allowed: What allow () returned for the call.
		"""
		with self.lock:
			if ((self.opened is None) or (allowed == SERVICE_BREAKER_PROBE)):
				self.count = 0
				self.opened = None
				self.trying = False

	def failure (self, allowed: int = SERVICE_BREAKER_ALLOWED) -> None:
		"""A call failed: the breaker opens with enough of them in a row, or again when it was the one that tried.

		Args:
			allowed: What allow () returned for the call.
		"""
		with self.lock:
			self.count += 1

			if (allowed == SERVICE_BREAKER_PROBE):
				self.opened = time.monotonic ()
				self.trying = False

			# a call that started before it opened does not end the turn of the one that tries
			elif ((self.opened is None) and (self.failures > 0) and (self.count >= self.failures)):
				self.opened = time.monotonic ()

class ServiceClient:
	"""The client of another service.

	Example:
		images = ServiceClient ("http://images:5004", timeout=5, connect_timeout=1, retries=2)

		result = images.get ("/api/images/42", request=request)
		if (result.ok ()):
			image = result.json ()

	The timeout is of the whole call with its retries. A GET, a HEAD, a PUT and a DELETE are sent again after a failed
	connection or a 502, 503 or 504; a POST and a PATCH only with an idempotency_key, and then also after a 409 with
	Retry-After, that says that the first one is still running. A response with any status is returned, an error is
	only a call without a response.

	The token of the user is not sent by itself: it is given in each call.

	Attributes:
		url: The address of the service.
		timeout: The time of each call with its retries, in seconds.
		connect_timeout: The time of each connection, in seconds.
		retries: How many times a call is sent again.
		breaker: Its ServiceBreaker.
	"""

	def __init__ (
		self, url: str, timeout: float, connect_timeout: float | None = None, retries: int = 0,
		breaker: ServiceBreaker | None = None, headers: dict | None = None,
		connections: int = SERVICE_DEFAULT_CONNECTIONS, max_response_size: int = SERVICE_DEFAULT_MAX_RESPONSE_SIZE,
		backoff: float = SERVICE_DEFAULT_BACKOFF, max_backoff: float = SERVICE_DEFAULT_MAX_BACKOFF,
		context: ssl.SSLContext | None = None
	):
		"""Creates the client of a service, it connects with its first call.

		Args:
			url: The address of the service, like "http://images:5004"; a path in it goes before the one of each call.
			timeout: The time of each call with its retries, in seconds. It has no default.
			connect_timeout: The time of each connection, in seconds; what is left of the call by default.
			retries: How many times a call is sent again.
			breaker: Its ServiceBreaker, or one of a class made from it; one with the defaults when it is not given.
			headers: The headers of every call.
			connections: How many connections wait open for the next call.
			max_response_size: The biggest response that is read, in bytes.
			backoff: The limit of the random wait before the first retry, in seconds; it doubles with each one.
			max_backoff: The longest limit of a wait.
			context: The SSLContext of an https address, the default one of Python when it is not given.

		Raises:
			ValueError: If the address is not http or https, it has a user or a query, or the timeout is not positive.
		"""
		parts = urlsplit (url)

		if ((parts.scheme not in SERVICE_SCHEMES) or (not parts.hostname)):
			raise ValueError (f"{url!r} is not the http or https address of a service")

		if (parts.username or parts.password or parts.query or parts.fragment):
			raise ValueError ("The address of a service has no user, query nor fragment")

		if ((timeout is None) or (timeout <= 0)):
			raise ValueError ("The timeout of a service is a positive time")

		if (parts.path.rstrip ("/") and (PATH_PATTERN.fullmatch (parts.path.rstrip ("/")) is None)):
			raise ValueError (f"{url!r} does not have the path of a service")

		self.url = url
		self.host = parts.hostname
		self.port = parts.port or SERVICE_SCHEMES[parts.scheme]
		self.prefix = parts.path.rstrip ("/")

		self.context = None
		if (parts.scheme == SECURE_SCHEME):
			self.context = context or ssl.create_default_context ()

		self.timeout = timeout
		self.connect_timeout = connect_timeout
		self.retries = retries
		self.breaker = breaker or ServiceBreaker ()
		self.headers = dict (headers or {})
		self.max_response_size = max_response_size
		self.backoff = backoff
		self.max_backoff = max_backoff

		# shared by every thread: the ones of cerver do not keep what is local to them between requests
		self.idle = queue.LifoQueue (connections)

	def close (self) -> None:
		"""Closes the connections that wait open."""
		try:
			while (True):
				self.idle.get_nowait ().shutdown ()

		except queue.Empty:
			pass

	def take (self, fresh: bool) -> ServiceConnection:
		"""Returns a connection: one that waits open, or a new one when the call can not be sent again."""
		result = None

		try:
			while ((not fresh) and (result is None)):
				result = self.idle.get_nowait ()

				# bytes that nobody asked for, or the end of the connection, arrived while it waited
				if ((result.sock is None) or (not result.sock.is_quiet ())):
					result.shutdown ()
					result = None

		except queue.Empty:
			pass

		return result or ServiceConnection (self.host, self.port, self.context)

	def keep (self, connection: ServiceConnection) -> None:
		"""Leaves a connection open for the next call, or closes it when there are enough."""
		connection.used = True

		try:
			self.idle.put_nowait (connection)

		except queue.Full:
			connection.shutdown ()

	def fields (
		self, headers: dict | None, content_type: str | None,
		request: int | None, token: str | None, idempotency_key: str | None
	) -> dict:
		"""Returns the headers of a call: the ones of the client, the ones of the request that it comes from and its own.

		Raises:
			ValueError: If a name or a value can not be a header.
		"""
		result = dict (self.headers)

		if (request is not None):
			inherited = (
				(HEADER_REQUEST_ID, http_request_get_id_string (request)),
				(HEADER_TRACE, http_request_get_custom_header_string (request, HEADER_TRACE))
			)

			# they come from a client: one that can not be a header is not sent, and the call is made
			for name, value in inherited:
				if (value and service_header_is_valid (name, value)):
					result[name] = value

		if (content_type is not None):
			result[HEADER_CONTENT_TYPE] = content_type

		if (token is not None):
			result[HEADER_AUTHORIZATION] = token

		if (idempotency_key is not None):
			result[HEADER_IDEMPOTENCY] = idempotency_key

		result.update (headers or {})

		for name, value in result.items ():
			if (not service_header_is_valid (name, value)):
				raise ValueError (f"{name!r} can not be sent as a header")

		return {name: str (value) for name, value in result.items ()}

	def send (
		self, method: str, target: str, body: bytes | None, headers: dict, deadline: float, fresh: bool
	) -> ServiceResponse:
		"""Sends a request once and reads its whole response against the deadline.

		Raises:
			TimeoutError: If the time of the call ended.
			OSError: If the connection failed.
			http.client.HTTPException: If what arrived is not a whole response.
			ServiceResponseTooBig: If the response is bigger than what is read.
		"""
		result = None

		connection = self.take (fresh)
		reused = connection.used

		# http.client lets the connection go before it reads a body that ends with it: its socket is closed here
		raw = None
		stale = False

		try:
			connection.open (deadline, self.connect_timeout)
			raw = connection.sock

			connection.request (method, target, body=body, headers=headers)

			response = connection.getresponse ()

			content = response.read (self.max_response_size + 1)
			if (len (content) > self.max_response_size):
				raise ServiceResponseTooBig (f"The response has more than {self.max_response_size} bytes")

			# a body that ended before its length or its last chunk is not a response; one without a length ends with
			# its connection
			if (response.length or (response.chunked and (not response.isclosed ()))):
				raise http.client.IncompleteRead (content)

			fields = {name.lower (): value for name, value in response.getheaders ()}
			result = ServiceResponse (response.status, fields, content)

			# after a 1xx comes the response of the same request: the connection is not of the next one
			closes = (
				response.will_close or (connection.sock is None) or (response.status < FINAL_STATUS) or
				(fields.get (HEADER_CONNECTION, "").lower () == CONNECTION_CLOSE) or raw.has_more ()
			)

		except BaseException as error:
			connection.close ()
			if (raw is not None):
				raw.shutdown ()

			# a connection that waited open can be closed by the service: it is tried once with a new one
			stale = reused and isinstance (error, (ConnectionError, http.client.RemoteDisconnected, ssl.SSLEOFError))
			if (not stale):
				raise

		if (stale):
			result = self.send (method, target, body, headers, deadline, True)

		elif (closes):
			connection.close ()
			raw.shutdown ()

		else:
			self.keep (connection)

		return result

	def wait (self, attempt: int, response: ServiceResponse | None, deadline: float) -> bool:
		"""Waits before a retry: a random time that grows, or what Retry-After says.

		Returns:
			False when the wait does not fit in what is left of the call, or when the breaker will still be open at its
			end: nothing is waited and it is not sent again.
		"""
		seconds = random.uniform (0, min (self.max_backoff, self.backoff * (2 ** attempt)))

		after = response.headers.get (HEADER_RETRY_AFTER) if (response is not None) else None
		if ((after is not None) and after.isascii () and after.isdigit ()):
			seconds = max (seconds, float (after))

		moment = time.monotonic () + seconds
		result = (moment < deadline) and (not self.breaker.denies (moment))
		if (result):
			time.sleep (seconds)

		return result

	def request (
		self, method: str, path: str,
		json: Any = None, body: bytes | str | None = None, params: dict | list | None = None,
		headers: dict | None = None, timeout: float | None = None, deadline: float | None = None,
		request: int | None = None, token: str | None = None, idempotency_key: str | None = None
	) -> ServiceResponse:
		"""Calls the service.

		Args:
			method: The method, like "GET".
			path: The path, like "/api/images/42".
			json: A value that is sent as a JSON body, instead of body.
			body: The body, a str is sent as utf-8.
			params: The values of the query.
			headers: More headers of this call.
			timeout: Another time for this call with its retries, in seconds.
			deadline: A service_deadline () that this call shares with others, the first of both ends the call.
			request: The HttpRequest that is being answered: its id and its traceparent are sent, when it has them.
			token: The value of the Authorization header of this call. The one of the user is never sent by itself.
			idempotency_key: The Idempotency-Key of this call, with it a POST and a PATCH are sent again too.

		Returns:
			The response, with any status. When the time ends in the middle of a retry, the last one that there was.

		Raises:
			ServiceTimeout: If the time ended, with the retries, and there was no response.
			ServiceUnavailable: If the breaker is open, at once: nothing was sent.
			ServiceError: If the service could not be reached or what it sent is not a response, in the last time that it
				was sent; also when there was a response before.
			ValueError: If the method, the path or the body is not one of a call, or a header can not be sent. Nothing
				is sent.
			TypeError: If the json can not be encoded.
		"""
		method = method.upper () if (isinstance (method, str)) else ""

		if (METHOD_PATTERN.fullmatch (method) is None):
			raise ValueError ("The method is not one of HTTP")

		if ((not isinstance (path, str)) or (PATH_PATTERN.fullmatch (path) is None)):
			raise ValueError (f"{path!r} is not a path of the service, its query goes in params")

		if ((json is None) and (body is not None) and (not isinstance (body, (bytes, str)))):
			raise ValueError ("The body of a call is bytes or a text")

		end = time.monotonic () + (self.timeout if (timeout is None) else timeout)
		if (deadline is not None):
			end = min (end, deadline)

		content, content_type = body, None
		if (json is not None):
			content, content_type = dumps (json), CONTENT_TYPE_JSON

		if (isinstance (content, str)):
			content = content.encode (TEXT_ENCODING)

		target = self.prefix + path
		if (params):
			target += "?" + urlencode (params)

		fields = self.fields (headers, content_type, request, token, idempotency_key)

		repeats = (method in SERVICE_RETRY_METHODS) or (idempotency_key is not None)

		return self.attempts (method, target, content, fields, end, repeats, idempotency_key is not None)

	def attempts (
		self, method: str, target: str, body: bytes | None, headers: dict, deadline: float, repeats: bool, keyed: bool
	) -> ServiceResponse:
		"""Sends a request until it has a response that is not sent again, its retries or its time end."""
		result = None
		error = None

		# the last response that there was: when the time ends in the middle of a retry, it is what the call got
		answered = None

		attempt = 0
		pending = True
		while (pending):
			# a time that already ended says nothing of the service; after a wait, the response that there was is the last one
			if (time.monotonic () >= deadline):
				break

			# the same when the breaker opened after it was sent: it is not sent again, and how it failed is what is told
			allowed = self.breaker.allow ()
			if (not allowed):
				if ((result is None) and (error is None)):
					raise ServiceUnavailable (f"The service {self.url} failed several times in a row")

				break

			answered = result or answered
			result, error = None, None

			try:
				result = self.send (method, target, body, headers, deadline, not repeats)

			except ServiceResponseTooBig:
				self.breaker.success (allowed)
				raise

			except (OSError, http.client.HTTPException) as failure:
				error = failure

			# whatever it is, the call that tried for the breaker says how it ended
			except BaseException:
				self.breaker.failure (allowed)
				raise

			failed = (result is None) or (result.status in SERVICE_RETRY_STATUSES)
			if (failed):
				self.breaker.failure (allowed)

			else:
				self.breaker.success (allowed)

			again = failed or (
				keyed and (result.status == SERVICE_CONFLICT_STATUS) and (HEADER_RETRY_AFTER in result.headers)
			)

			# only the clock says that the time ended: a connection that took too long can be tried again
			pending = (
				again and repeats and (attempt < self.retries) and (time.monotonic () < deadline) and
				self.wait (attempt, result, deadline)
			)

			attempt += 1

		# the clock is read once, both decisions are of the same moment
		ended = time.monotonic () >= deadline
		if ((result is None) and ended):
			result = answered

		if (result is None):
			if (ended):
				raise ServiceTimeout (f"The call to {self.url} did not end in time") from error

			raise ServiceError (f"The call to {self.url} failed: {error}") from error

		return result

	def get (self, path: str, **options) -> ServiceResponse:
		"""Sends a GET, see request ()."""
		return self.request ("GET", path, **options)

	def head (self, path: str, **options) -> ServiceResponse:
		"""Sends a HEAD, see request ()."""
		return self.request ("HEAD", path, **options)

	def post (self, path: str, **options) -> ServiceResponse:
		"""Sends a POST, see request ()."""
		return self.request ("POST", path, **options)

	def put (self, path: str, **options) -> ServiceResponse:
		"""Sends a PUT, see request ()."""
		return self.request ("PUT", path, **options)

	def patch (self, path: str, **options) -> ServiceResponse:
		"""Sends a PATCH, see request ()."""
		return self.request ("PATCH", path, **options)

	def delete (self, path: str, **options) -> ServiceResponse:
		"""Sends a DELETE, see request ()."""
		return self.request ("DELETE", path, **options)
