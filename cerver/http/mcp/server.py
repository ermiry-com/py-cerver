"""An MCP server in the routes of a service: its tools, who can call them and the answers of each request."""

import inspect
import math
import sys
from typing import Any, Callable, NamedTuple, Optional, Sequence

from ...lib import lib_c_string
from ...utils.log import cerver_log_warning

from ..decorators import HttpGroup
from ..requests.getters import http_request_get_custom_header
from ..requests.values import http_request_get_body_string
from ..responses.core import http_response_add_content_length_header
from ..responses.core import http_response_compile, http_response_create, http_response_delete, http_response_send
from ..responses.core import http_response_fields, http_response_fields_add
from ..requests.methods import REQUEST_METHOD_DELETE, REQUEST_METHOD_GET, REQUEST_METHOD_POST
from ..schemas import HttpSchemaError
from ..status import HTTP_STATUS_ACCEPTED, HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_FORBIDDEN, HTTP_STATUS_INTERNAL_SERVER_ERROR
from ..status import HTTP_STATUS_METHOD_NOT_ALLOWED, HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from ..status import HTTP_STATUS_SERVICE_UNAVAILABLE, HTTP_STATUS_TOO_MANY_REQUESTS, HTTP_STATUS_UNAUTHORIZED

from .protocol import MCP_BODY_MAX, MCP_LIST_TTL_MS, MCP_VERSIONS_BEFORE
from .protocol import MCP_CACHE_PUBLIC, MCP_INVALID_PARAMS, MCP_METHOD_NOT_FOUND
from .protocol import MCP_METHOD_CALL, MCP_METHOD_DISCOVER, MCP_METHOD_INITIALIZE, MCP_METHOD_LIST, MCP_METHOD_PING
from .protocol import McpFailure, McpInfo, McpMessage
from .protocol import mcp_complete, mcp_discover, mcp_encode, mcp_error, mcp_initialize, mcp_message, mcp_reply
from .tools import MCP_TOOL_TIMEOUT, McpTool, mcp_problem

__all__ = [
	"MCP_REJECTION_STATUSES",
	"McpRejection", "McpResponse", "HttpMcp"
]

MCP_HEADER_ORIGIN = "Origin"

MCP_ORIGIN_SCHEME = "https://"
MCP_ORIGIN_SEPARATOR = "/"

# the most bytes of a character of a body
MCP_CHARACTER_SIZE = 4

# what an authentication can answer instead of who calls
MCP_REJECTION_STATUSES = (HTTP_STATUS_UNAUTHORIZED, HTTP_STATUS_FORBIDDEN, HTTP_STATUS_TOO_MANY_REQUESTS)

# in the first of the revisions of before, the arguments that are wrong are an error of the protocol
MCP_VERSION_ARGUMENTS_ERROR = MCP_VERSIONS_BEFORE[-1]

MCP_RESPONSE_HEADERS = {"Content-Type": "application/json", "Cache-Control": "no-store"}

MCP_ALLOW = {"Allow": "POST"}

MCP_ERRORS_JOIN = " "

TEXT_ENCODING = "utf-8"

class McpRejection:
	"""What the authentication of a server returns for a request that does not enter.

	Attributes:
		status: 401, 403 or 429.
		headers: The headers of the response, like the WWW-Authenticate that a client needs to ask for its permission.
	"""

	def __init__ (self, status: int = HTTP_STATUS_UNAUTHORIZED, headers: dict | None = None):
		if (status not in MCP_REJECTION_STATUSES):
			raise ValueError (f"{status} is not the status of a rejection")

		self.status = status
		self.headers = headers

class McpResponse (NamedTuple):
	"""The response of a request: its status, its JSON or None without a body, and its own headers."""

	status: int
	data: Optional[dict] = None
	headers: Optional[dict] = None

def mcp_log_error (error: BaseException) -> None:
	"""Writes only the type of an error to the log of cerver: its text may have what was asked."""
	cerver_log_warning (f"A request of MCP failed: {type (error).__name__}".encode (TEXT_ENCODING))

def mcp_origin_allowed (origin: str | None, origins: Sequence[str]) -> bool:
	"""Returns if a request can come from its origin: one without it is not from a page, and one with it is of a known host over https."""
	if (not origin):
		return True

	# the whole value: what a browser sends has no path, and two of them are joined by cerver
	return origin in [MCP_ORIGIN_SCHEME + host for host in origins]

def mcp_header (request: int, name: str) -> str | None:
	"""Returns a header of a request, None only when it does not have it: one that is not a text is not a missing one."""
	value = http_request_get_custom_header (request, lib_c_string (name))

	return value.decode (TEXT_ENCODING, "replace") if (value is not None) else None

def mcp_origins (origins: Sequence[str]) -> tuple:
	"""Returns the hosts of the known pages.

	Raises:
		TypeError: If they are one text, that would be read as its letters.
	"""
	if (isinstance (origins, (str, bytes))):
		raise TypeError ("The origins are a list of hosts")

	origins = tuple (origins)

	for origin in origins:
		if (not isinstance (origin, str)):
			raise TypeError ("The origins are a list of hosts")

		# the host of a page as its browser sends it: without its scheme and without a path
		if ((not origin) or (MCP_ORIGIN_SEPARATOR in origin)):
			raise ValueError ("An origin is a host, like app.example.com")

	return origins

def mcp_is_nobody (caller: Any) -> bool:
	"""Returns if an authentication did not say who calls.

	Nobody is a value that is false, like None; what has to be awaited or is made by steps, that nobody
	awaits here; an exception or a class, that were returned instead of raised or created; and a response.
	"""
	if ((inspect.iscoroutine (caller)) or (inspect.isgenerator (caller))):
		# it never runs, and one that is not closed warns when it is collected
		try:
			caller.close ()

		# one that already runs in another place can not be closed here
		except Exception:
			pass

		return True

	# what is of the application, like a pool that can be awaited, is not closed here
	if ((inspect.isawaitable (caller)) or (inspect.isasyncgen (caller))):
		return True

	return (not caller) or (isinstance (caller, (BaseException, McpResponse, type)))

def mcp_is_async (function: Callable) -> bool:
	"""Returns if a function, or the one of an object that is called, returns something to await or made by steps."""
	# a class is called at once, what its instances do when they are called is another thing
	functions = (function,) if (isinstance (function, type)) else (function, getattr (function, "__call__", None))

	return any (
		(inspect.iscoroutinefunction (item)) or (inspect.isasyncgenfunction (item)) or (inspect.isgeneratorfunction (item)) for item in functions
	)

def mcp_arguments_text (errors: dict) -> str:
	return MCP_ERRORS_JOIN.join (f"{name}: {message}" for name, message in errors.items ())

class HttpMcp:
	"""An MCP server without sessions or streams, each request has who calls and is answered whole.

	Its tools are only as closed as the authentication that mount () gets: whoever it lets in can call
	every tool, see mount ().

	Example:
		mcp = HttpMcp ("items", version="1.0")

		@mcp.tool ("item_find", ItemQuery, description="Finds the items of an organization")
		def item_find (caller, values: dict) -> dict:
			return items_find (caller.organization, values)

		mcp.mount (api, "/mcp", authenticate=request_caller)

	Attributes:
		info: The McpInfo, what the server says of itself.
		tools: The McpTool of each tool by its name, in the order that they were added.
	"""

	def __init__ (
		self, name: str, version: str, title: str | None = None, instructions: str | None = None,
		ttl_ms: int = MCP_LIST_TTL_MS, body_max: int = MCP_BODY_MAX, on_error: Callable[[BaseException], None] | None = None
	):
		"""Creates a server.

		Args:
			name: Its name.
			version: Its version.
			title: The name that a person reads, the name by default.
			instructions: What a model has to know to use its tools.
			ttl_ms: How long a client can keep its tools, in milliseconds.
			body_max: The most characters of the body of a request.
			on_error: Called with each exception whose text is not answered; by default its type goes to the log.
		"""
		if ((isinstance (ttl_ms, bool)) or (not isinstance (ttl_ms, (int, float)))):
			raise TypeError ("The time that the tools can be kept is a number of milliseconds")

		if ((not math.isfinite (ttl_ms)) or (ttl_ms < 0)):
			raise ValueError ("The time that the tools can be kept is not less than zero")

		if ((isinstance (body_max, bool)) or (not isinstance (body_max, int))):
			raise TypeError ("The most characters of a body are a whole number")

		if (body_max <= 0):
			raise ValueError ("The most characters of a body are more than zero")

		if (body_max > (sys.maxsize // MCP_CHARACTER_SIZE)):
			raise ValueError ("The bytes of the most characters of a body do not fit in the limit of cerver")

		self.info = McpInfo (name, version, title, instructions, ttl_ms)
		self.tools = {}
		self.body_max = body_max
		self.on_error = on_error or mcp_log_error

	def tool (
		self, name: str, schema: type | None = None, description: str | None = None, title: str | None = None,
		output: type | None = None, annotations: dict | None = None, timeout: float = MCP_TOOL_TIMEOUT
	) -> Callable[[Callable], Callable]:
		"""Returns a decorator that adds a function (caller, values) as a tool.

		The function returns its data, raises McpToolError with what the model can correct, and checks
		the permission of its caller over what it read. With a deadline argument it gets the value of
		time.monotonic () when its time ends: a function that runs can not be stopped from outside.

		Args:
			name: The name of the tool.
			schema: The HttpSchema of its arguments; one that it does not have is rejected.
			description: What it does, a model reads it as an instruction; the docstring of the function by default.
			title: The name that a person reads.
			output: The HttpSchema of its data.
			annotations: Its hints, like {"readOnlyHint": True}.
			timeout: The seconds that it has.

		Raises:
			ValueError: If the server already has a tool with the name.
			TypeError: If a schema is not an HttpSchema.
		"""
		def decorator (function: Callable) -> Callable:
			if (name in self.tools):
				raise ValueError (f"The tool {name} already exists")

			self.tools[name] = McpTool (name, function, schema, description, title, output, annotations, timeout)

			return function

		return decorator

	def guard (self, error: BaseException) -> None:
		try:
			self.on_error (error)

		except BaseException:
			pass

	def call (self, message: McpMessage, caller: Any) -> dict:
		"""Returns the result of a tools/call.

		Raises:
			McpFailure: If the tool does not exist.
		"""
		tool = self.tools.get (message.params.get ("name")) if (isinstance (message.params.get ("name"), str)) else None

		if (tool is None):
			raise McpFailure (MCP_INVALID_PARAMS, "Unknown tool", HTTP_STATUS_BAD_REQUEST if (message.modern) else HTTP_STATUS_OK)

		errors = None

		try:
			values = tool.values (message.params.get ("arguments"))

		except HttpSchemaError as error:
			errors = error.errors

		if (errors is not None):
			if (message.version == MCP_VERSION_ARGUMENTS_ERROR):
				raise McpFailure (MCP_INVALID_PARAMS, "Invalid arguments", HTTP_STATUS_OK, {"errors": errors})

			return mcp_problem (mcp_arguments_text (errors))

		result = tool.call (caller, values, self.guard)

		# before the current revision the data with its shape is always an object
		if ((not message.modern) and (not isinstance (result.get ("structuredContent", {}), dict))):
			del result["structuredContent"]

		return result

	def caller (self, authenticate: Callable[[], Any]) -> Any:
		"""Returns what an authentication returned; an error of the protocol that it raises is one more error, not an answer."""
		failed = None

		try:
			return authenticate ()

		except McpFailure as failure:
			failed = failure

		raise RuntimeError ("The authentication raised an error of the protocol") from failed

	def result (self, message: McpMessage, caller: Any) -> dict:
		"""Returns the result of a request.

		Raises:
			McpFailure: If the method or the tool does not exist.
		"""
		if ((message.method == MCP_METHOD_DISCOVER) and message.modern):
			return mcp_discover (self.info)

		if ((message.method == MCP_METHOD_INITIALIZE) and (not message.modern)):
			return mcp_initialize (self.info, message.params)

		if ((message.method == MCP_METHOD_PING) and (not message.modern)):
			return {}

		if (message.method == MCP_METHOD_LIST):
			result = {"tools": [tool.describe () for tool in list (self.tools.values ())]}

			if (message.modern):
				result.update ({"ttlMs": self.info.ttl_ms, "cacheScope": MCP_CACHE_PUBLIC})

			return result

		if (message.method == MCP_METHOD_CALL):
			return self.call (message, caller)

		raise McpFailure (MCP_METHOD_NOT_FOUND, "Method not found", HTTP_STATUS_NOT_FOUND if (message.modern) else HTTP_STATUS_OK)

	def post (
		self, body: str | Callable[[], Optional[str]] | None, headers: Callable[[str], Optional[str]],
		authenticate: Callable[[], Any], origins: Sequence[str] = ()
	) -> McpResponse:
		"""Answers a POST: one request, one response. It never raises.

		Args:
			body: The body of the request, or a function that returns it: it is called once who calls is known.
			headers: Returns the value of a header of the request by its name, None without it.
			authenticate: Returns who calls, or a McpRejection.
			origins: The hosts of the pages that can call, like "app.example.com".

		Returns:
			The McpResponse.
		"""
		reference = None

		# also a SystemExit: ctypes ignores it, and the request would not have its response
		try:
			if (not mcp_origin_allowed (headers (MCP_HEADER_ORIGIN), mcp_origins (origins))):
				return McpResponse (HTTP_STATUS_FORBIDDEN)

			caller = self.caller (authenticate)

			if (isinstance (caller, McpRejection)):
				return McpResponse (caller.status, None, caller.headers)

			# an authentication that returns nobody is one that rejected
			if (mcp_is_nobody (caller)):
				return McpResponse (HTTP_STATUS_UNAUTHORIZED)

			message = mcp_message (body () if (callable (body)) else body, headers, self.body_max)

			# a notification has no answer
			if (message.is_notification ()):
				return McpResponse (HTTP_STATUS_ACCEPTED)

			reference = message.reference

			result = self.result (message, caller)

			return McpResponse (HTTP_STATUS_OK, mcp_reply (reference, {"result": mcp_complete (self.info, result) if (message.modern) else result}))

		except McpFailure as failure:
			if (failure.reference is None):
				failure.reference = reference

			return McpResponse (failure.status, mcp_error (failure))

		except BaseException as error:
			self.guard (error)

			return McpResponse (HTTP_STATUS_SERVICE_UNAVAILABLE)

	def other (self) -> McpResponse:
		"""Answers a GET or a DELETE: there are no streams to open nor sessions to end."""
		return McpResponse (HTTP_STATUS_METHOD_NOT_ALLOWED, None, MCP_ALLOW)

	def send (self, http_receive: int, answer: McpResponse) -> None:
		"""Sends a response, with nothing in its body when it has no data. A request always has one.

		What can not be sent, like the header of a rejection that cerver does not take, is answered with a 500
		without a body, and its error goes to on_error.
		"""
		try:
			self.send_answer (http_receive, answer)

		except BaseException as error:
			self.guard (error)

			# when also this one fails there is nothing else to send, and cerver ends the request
			try:
				self.send_answer (http_receive, McpResponse (HTTP_STATUS_INTERNAL_SERVER_ERROR))

			except BaseException as again:
				self.guard (again)

	def send_answer (self, http_receive: int, answer: McpResponse) -> None:
		"""Creates and sends a response; everything that can fail does it before anything is sent."""
		body = b""
		headers = dict (answer.headers or {})

		if (answer.data is not None):
			body = mcp_encode (answer.data)
			headers = {**MCP_RESPONSE_HEADERS, **headers}

		fields = http_response_fields (headers)

		response = http_response_create (answer.status, body or None, len (body))
		if (not response):
			raise RuntimeError ("The response could not be created")

		try:
			http_response_fields_add (response, fields, is_new=True)
			http_response_add_content_length_header (response, len (body))

			if (http_response_compile (response)):
				raise RuntimeError ("The response could not be compiled")

			http_response_send (response, http_receive)

		finally:
			http_response_delete (response)

	def mount (self, group: HttpGroup, path: str, authenticate: Callable[[int], Any], origins: Sequence[str] = (), **settings) -> None:
		"""Adds the server to a group: POST answers the requests, GET and DELETE answer 405.

		Args:
			group: The HttpGroup.
			path: The path relative to the group, like "/mcp".
			authenticate: Called with the HttpRequest of each POST before its body is read. It returns who calls,
				that each tool gets, or a McpRejection with 401, 403 or 429 and its headers. Nobody is answered 401:
				None or another false value, an exception, a class or a response that was returned, and what has
				to be awaited or is made by steps. An exception that it raises is answered 503 and nothing of the request runs. It can not
				be async. **Any other value is who calls and enters:** an authentication that returns True, or the
				same value for every request, leaves each tool open to anyone who reaches the route.
			origins: The hosts of the pages that can call, as a browser sends them: in lower case and without the port 443. A request without an Origin is not from a page and enters.
			**settings: The settings of the three endpoints. They have a max_body_size of their own when it is not given,
				the bytes that body_max characters can have: a bigger body is answered 413 before the authentication. It
				replaces the one of the group and of the cerver, also a smaller one: with max_body_size=None they have theirs,
				and with 0 the one of the cerver, not the one of the group.
				The body of a request is read whole, also in a group that reads its bodies by pieces.

		Raises:
			TypeError: If there is no authentication, or it is async: a server without one does not start.
			ValueError: If an origin is not a host, or if the body is asked for by pieces.
		"""
		if (not callable (authenticate)):
			raise TypeError ("An MCP server needs its authentication")

		if (mcp_is_async (authenticate)):
			raise TypeError ("The authentication of an MCP server can not be async")

		origins = mcp_origins (origins)

		if (not isinstance (group, HttpGroup)):
			raise TypeError ("An MCP server is added to an HttpGroup")

		if (settings.get ("body_streaming")):
			raise ValueError ("An MCP server does not read its body by pieces")

		# the one of its group is not inherited
		settings["body_streaming"] = False

		def post (http_receive: int, request: int) -> None:
			answer = self.post (
				lambda: http_request_get_body_string (request),
				lambda name: mcp_header (request, name),
				lambda: authenticate (request), origins
			)

			self.send (http_receive, answer)

		def other (http_receive: int, request: int) -> None:
			self.send (http_receive, self.other ())

		# cerver has the whole body before it calls a handler, also the one of a method that is not taken
		settings.setdefault ("max_body_size", self.body_max * MCP_CHARACTER_SIZE)

		group.add (REQUEST_METHOD_POST, path, post, **settings)
		group.add (REQUEST_METHOD_GET, path, other, **settings)
		group.add (REQUEST_METHOD_DELETE, path, other, **settings)
