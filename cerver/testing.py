"""A client that tests the routes of an application against its real cerver, without a fixed port or another process."""

import http.client
import socket
import threading
import time
import uuid

from json import dumps, loads
from typing import Any, Callable

from .core import CERVER_LISTENER_MAIN
from .core import cerver_listener_get_port, cerver_set_drain_timeout
from .core import cerver_start, cerver_shutdown, cerver_teardown

__all__ = [
	"HTTP_TEST_ADDRESS", "HTTP_TEST_TIMEOUT", "HTTP_TEST_DRAIN_SECONDS",
	"HttpTestResponse", "HttpTestClient"
]

HTTP_TEST_ADDRESS = "127.0.0.1"

# how long the start, the stop and each request can take, in seconds
HTTP_TEST_TIMEOUT = 5.0

# how long the teardown waits for the requests that did not end, 0 would wait forever
HTTP_TEST_DRAIN_SECONDS = 1

HTTP_TEST_POLL_SECONDS = 0.005

HTTP_TEST_DISCARD_SIZE = 1 << 16

HTTP_TEST_FILE_CONTENT_TYPE = "application/octet-stream"

TEXT_ENCODING = "utf-8"

CONTENT_TYPE_NAME = "content-type"
CONNECTION_NAME = "connection"

class HttpTestResponse:
	"""The response to a request of a test.

	Attributes:
		status: The status, as an int.
		headers: The headers, an http.client.HTTPMessage: headers["content-type"], headers.get_all ("set-cookie").
		body: The body, as bytes.
	"""

	def __init__ (self, status: int, headers: http.client.HTTPMessage, body: bytes):
		self.status = status
		self.headers = headers
		self.body = body

	def text (self) -> str:
		"""Returns the body as utf-8 text."""
		return self.body.decode (TEXT_ENCODING)

	def json (self) -> Any:
		"""Returns the value of a JSON body."""
		return loads (self.body)

def http_test_multi_part (values: dict, files: dict) -> tuple:
	"""Encodes a multi-part form.

	Args:
		values: The text values by their name.
		files: The files by their name, each one is (filename, content) or (filename, content, content type).

	Returns:
		The body, and its content type with the boundary.
	"""
	boundary = uuid.uuid4 ().hex
	body = bytearray ()

	for name, value in values.items ():
		body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode (TEXT_ENCODING)

	for name, (filename, content, *content_type) in files.items ():
		body += (
			f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{filename}\"\r\n"
			f"Content-Type: {content_type[0] if (content_type) else HTTP_TEST_FILE_CONTENT_TYPE}\r\n\r\n"
		).encode (TEXT_ENCODING)
		body += content + b"\r\n"

	body += f"--{boundary}--\r\n".encode (TEXT_ENCODING)

	return bytes (body), f"multipart/form-data; boundary={boundary}"

class HttpTestClient:
	"""Runs a web cerver in a thread while a test sends requests to it.

	Example:
		def create_service (port: int) -> int:
			service = http_cerver_configuration ("items", port=port)
			items_register (http_cerver_get (service))
			return service

		def test_item_not_found ():
			with HttpTestClient (create_service) as client:
				response = client.get ("/api/items/6564b0c1e5a5b0f0a1b2c3d4")

				assert response.status == 404
				assert response.json () == {"error": "Not found!"}

	Nothing is simulated: a request goes through the parser, the authentication and the routes of cerver.

	A request without a response in time is a TimeoutError, and its handler has the same time again to end, or the exit is
	a RuntimeError; its connection is open until then, so the handler does not see that the client left. What a handler
	does after its response is not checked.

	Attributes:
		cerver: The cerver.
		port: The port where it listens.
	"""

	def __init__ (self, create: Callable [[int], int | None], timeout: float = HTTP_TEST_TIMEOUT):
		"""Prepares a client, its cerver is created when it enters its context.

		Args:
			create: A function that gets a port, and returns the configured cerver without starting it. The port is 0,
				any free one, and a cerver with another one is an error.
			timeout: How long the start, the stop and each wait for bytes of a response can take, in seconds. A response
				that never stops to arrive is not ended by it.
		"""
		self.create = create
		self.timeout = timeout

		self.cerver = None
		self.port = 0

		self.thread = None

		# the sockets of the requests that got no response in time
		self.pending = []

	def __enter__ (self) -> "HttpTestClient":
		self.cerver = self.create (0)
		if (not self.cerver):
			raise RuntimeError ("The cerver of the test was not created")

		# with a fixed one, the requests could be answered by another process that already has it
		if (cerver_listener_get_port (self.cerver, CERVER_LISTENER_MAIN)):
			self.release ()
			raise RuntimeError ("The cerver of the test does not use the port that its function gets")

		cerver_set_drain_timeout (self.cerver, HTTP_TEST_DRAIN_SECONDS)

		self.thread = threading.Thread (target=cerver_start, args=(self.cerver,), daemon=True)
		self.thread.start ()

		try:
			self.port = self.port_wait ()

		except BaseException:
			# Python does not call __exit__ () when __enter__ () fails
			self.stop ()
			raise

		return self

	def __exit__ (self, error_type: Any, error: Any, error_traceback: Any) -> None:
		stuck = [connection for connection in self.pending if (not self.pending_ended (connection))]

		# the error of the test says more than these ones
		try:
			self.stop ()

		except RuntimeError:
			if (error_type is None):
				raise

		if (stuck and (error_type is None)):
			raise RuntimeError (f"{len (stuck)} requests of the test did not end, the memory of their cerver is not released")

	def port_accepts (self, port: int) -> bool:
		"""Returns if a port accepts a connection."""
		with socket.socket (socket.AF_INET, socket.SOCK_STREAM) as connection:
			connection.settimeout (self.timeout)
			return connection.connect_ex ((HTTP_TEST_ADDRESS, port)) == 0

	def port_wait (self) -> int:
		"""Waits until the cerver accepts connections.

		Returns:
			Its port.

		Raises:
			RuntimeError: If the cerver failed to start, or if it did not listen in time.
		"""
		deadline = time.monotonic () + self.timeout

		# the port is known since the bind (), before the listen ()
		port = cerver_listener_get_port (self.cerver, CERVER_LISTENER_MAIN)
		while ((not port) or (not self.port_accepts (port))):
			if (not self.thread.is_alive ()):
				raise RuntimeError ("The cerver of the test failed to start, its log has the reason")

			if (time.monotonic () >= deadline):
				raise RuntimeError (f"The cerver of the test did not listen in {self.timeout} seconds")

			time.sleep (HTTP_TEST_POLL_SECONDS)
			port = cerver_listener_get_port (self.cerver, CERVER_LISTENER_MAIN)

		return port

	def pending_ended (self, connection: socket.socket) -> bool:
		"""Waits until cerver closes the connection of a request that got no response in time."""
		deadline = time.monotonic () + self.timeout
		ended = False

		try:
			while ((not ended) and (time.monotonic () < deadline)):
				ended = not connection.recv (HTTP_TEST_DISCARD_SIZE)

		except TimeoutError:
			pass

		except OSError:
			ended = True

		finally:
			connection.close ()

		return ended

	def release (self) -> None:
		"""Releases the cerver, that must not be running."""
		# it is forgotten first: a KeyboardInterrupt during the call does not let it be released again
		cerver, self.cerver = self.cerver, None
		cerver_teardown (cerver)

	def stop (self) -> None:
		"""Stops the cerver, waits for its thread and releases it.

		Raises:
			RuntimeError: If cerver_start () did not return, the cerver can not be released while it runs.
		"""
		if (self.cerver):
			cerver_shutdown (self.cerver)

			self.thread.join (self.timeout)
			if (self.thread.is_alive ()):
				raise RuntimeError ("The cerver of the test did not stop, it is not released")

			self.release ()

	def request (
		self, method: str, path: str,
		body: bytes | str | None = None, json: Any = None, headers: dict | None = None
	) -> HttpTestResponse:
		"""Sends a request and waits for its response.

		Args:
			method: The method, like "GET".
			path: The path with its query.
			body: The body, a str is sent as utf-8.
			json: A value that is sent as a JSON body, instead of body.
			headers: The headers of the request. It asks to close its connection; with a Connection of its own that keeps
				it, a request that ends after its timeout counts as one that did not end.

		Returns:
			The response.

		Raises:
			TimeoutError: If there is no response in time.
			http.client.HTTPException: If cerver closed the connection without a complete response.
			ConnectionError: If it closed it before it got the whole body.
		"""
		fields = dict (headers or {})

		# each request has its own connection, and a cerver that keeps it would not tell when its handler ended
		if (all (name.lower () != CONNECTION_NAME for name in fields)):
			fields["Connection"] = "close"
		content = body.encode (TEXT_ENCODING) if (isinstance (body, str)) else body

		if (json is not None):
			content = dumps (json).encode (TEXT_ENCODING)
			if (all (name.lower () != CONTENT_TYPE_NAME for name in fields)):
				fields["Content-Type"] = "application/json"

		connection = http.client.HTTPConnection (HTTP_TEST_ADDRESS, self.port, timeout=self.timeout)

		try:
			connection.connect ()

			# http.client closes its own when the time ends, and this one tells if the request ended later
			pending = connection.sock.dup ()
			pending.settimeout (self.timeout)

			try:
				connection.request (method, path, body=content, headers=fields)

				response = connection.getresponse ()
				result = HttpTestResponse (response.status, response.headers, response.read ())

			except TimeoutError:
				self.pending.append (pending)
				raise

			except BaseException:
				pending.close ()
				raise

			pending.close ()

		finally:
			connection.close ()

		return result

	def get (self, path: str, **options) -> HttpTestResponse:
		"""Sends a GET request, see request ()."""
		return self.request ("GET", path, **options)

	def head (self, path: str, **options) -> HttpTestResponse:
		"""Sends a HEAD request, see request ()."""
		return self.request ("HEAD", path, **options)

	def post (self, path: str, **options) -> HttpTestResponse:
		"""Sends a POST request, see request ()."""
		return self.request ("POST", path, **options)

	def put (self, path: str, **options) -> HttpTestResponse:
		"""Sends a PUT request, see request ()."""
		return self.request ("PUT", path, **options)

	def patch (self, path: str, **options) -> HttpTestResponse:
		"""Sends a PATCH request, see request ()."""
		return self.request ("PATCH", path, **options)

	def delete (self, path: str, **options) -> HttpTestResponse:
		"""Sends a DELETE request, see request ()."""
		return self.request ("DELETE", path, **options)

	def upload (
		self, path: str, files: dict, values: dict | None = None,
		method: str = "POST", headers: dict | None = None
	) -> HttpTestResponse:
		"""Sends a multi-part form with files.

		Args:
			path: The path with its query.
			files: The files by their name, each one is (filename, content) or (filename, content, content type).
			values: The text values of the form by their name.
			method: The method.
			headers: More headers of the request.

		Returns:
			The response.
		"""
		body, content_type = http_test_multi_part (values or {}, files)

		# the one with the boundary replaces any other
		fields = {name: value for name, value in (headers or {}).items () if (name.lower () != CONTENT_TYPE_NAME)}
		fields["Content-Type"] = content_type

		return self.request (method, path, body=body, headers=fields)
