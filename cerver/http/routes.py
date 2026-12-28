"""The routes of an application: its groups, and what runs for each request."""

from inspect import isasyncgenfunction
from inspect import iscoroutinefunction
from inspect import isgeneratorfunction
from typing import Any
from typing import Callable

from ..native import Context as HttpContext

from .errors import HttpAppError

__all__ = ["HttpGroup", "HttpRoute"]

Handler = Callable[[HttpContext], Any]

# the values of CerverHttpMethod
METHODS = {"DELETE": 0, "GET": 1, "POST": 3, "PUT": 4, "PATCH": 28}

def path_join (prefix: str, path: str) -> str:
	"""Joins a prefix and a path, with one / between them and none at the end.

	Args:
		prefix: The prefix of the group, "" for the root.
		path: The path inside of it, with or without its first /.
	"""
	parts = [part for part in (prefix.strip ("/"), path.strip ("/")) if (part)]

	return "/" + "/".join (parts)

def is_deferred (method: Any) -> bool:
	"""Returns whether a call of a method does not run it: it returns a coroutine or a generator."""
	return iscoroutinefunction (method) or isasyncgenfunction (method) or isgeneratorfunction (method)

def handler_check (method: Any) -> Any:
	"""Returns a method that an application can call for a request.

	Raises:
		HttpAppError: If it can not be called, or it is a coroutine or a generator: its result would be taken as a user
			or a response.
	"""
	if ((not callable (method)) or (is_deferred (method)) or (is_deferred (type (method).__call__))):
		raise HttpAppError (f"a request needs a method that is not a coroutine or a generator: {method!r}")

	return method

class HttpRoute:
	"""A handler with its method, its path, and what runs before it."""

	def __init__ (self, group: "HttpGroup", method: str, path: str, handler: Handler, auth: Handler | None) -> None:
		self.group = group
		self.method = method
		self.path = path
		self.handler = handler
		self.own_auth = auth

		# set when the application starts
		self.auth: Handler | None = None
		self.middlewares: tuple = ()

	def compile (self) -> None:
		"""Takes what the route inherits from its groups, the outer ones first."""
		self.auth = self.own_auth if (self.own_auth is not None) else self.group.find_auth ()
		self.middlewares = tuple (self.group.find_middlewares ())

class HttpGroup:
	"""A prefix, with the authentication and the middlewares of its routes and of its groups."""

	def __init__ (self, prefix: str = "", parent: "HttpGroup | None" = None, auth: Handler | None = None) -> None:
		"""Creates a group, an application does it with its group ().

		Args:
			prefix: The complete prefix.
			parent: The group that has it.
			auth: The authentication of its routes, the one of the parent without it.
		"""
		self.prefix = prefix
		self.parent = parent
		self.auth = handler_check (auth) if (auth is not None) else None

		self.middlewares: list = []
		self.root: HttpGroup = parent.root if (parent) else self
		self.routes: list = parent.routes if (parent) else []
		self.frozen = False

	def check_open (self) -> None:
		"""Raises an HttpAppError when the application already started."""
		if (self.root.frozen):
			raise HttpAppError ("the routes are added before the application starts")

	def group (self, prefix: str, auth: Handler | None = None) -> "HttpGroup":
		"""Creates a group inside of this one.

		Args:
			prefix: Its prefix, like "/items", after the one of this group.
			auth: The authentication of its routes, the one of this group without it.
		"""
		self.check_open ()

		return HttpGroup (path_join (self.prefix, prefix), self, auth)

	def before (self, middleware: Handler) -> Handler:
		"""Adds a middleware, that runs after the authentication and before the handlers.

		The next ones and the handler do not run when it answers the request, or when it returns a value: that is the
		response then. It is used as a decorator.
		"""
		self.check_open ()

		self.middlewares.append (handler_check (middleware))

		return middleware

	def route (self, method: str, path: str = "", auth: Handler | None = None) -> Callable[[Handler], Handler]:
		"""Returns the decorator that adds a handler.

		Args:
			method: DELETE, GET, PATCH, POST or PUT; a GET also answers HEAD.
			path: Its path in the group, with its params: "/:id", or "/:id<objectid>" to validate it.
			auth: Its authentication, the one of its group without it. It returns the user, that is left in
				context.user, or None or False to answer with 401.
		"""
		if (method not in METHODS):
			raise HttpAppError (f"unknown method: {method}")

		if (auth is not None):
			handler_check (auth)

		def add (handler: Handler) -> Handler:
			self.check_open ()

			handler_check (handler)
			self.routes.append (HttpRoute (self, method, path_join (self.prefix, path), handler, auth))

			return handler

		return add

	def delete (self, path: str = "", auth: Handler | None = None) -> Callable[[Handler], Handler]:
		"""Adds the handler of a DELETE, like route ()."""
		return self.route ("DELETE", path, auth)

	def get (self, path: str = "", auth: Handler | None = None) -> Callable[[Handler], Handler]:
		"""Adds the handler of a GET, like route ()."""
		return self.route ("GET", path, auth)

	def patch (self, path: str = "", auth: Handler | None = None) -> Callable[[Handler], Handler]:
		"""Adds the handler of a PATCH, like route ()."""
		return self.route ("PATCH", path, auth)

	def post (self, path: str = "", auth: Handler | None = None) -> Callable[[Handler], Handler]:
		"""Adds the handler of a POST, like route ()."""
		return self.route ("POST", path, auth)

	def put (self, path: str = "", auth: Handler | None = None) -> Callable[[Handler], Handler]:
		"""Adds the handler of a PUT, like route ()."""
		return self.route ("PUT", path, auth)

	def find_auth (self) -> Handler | None:
		"""Returns the authentication of the nearest group that has one."""
		inherited = self.parent.find_auth () if (self.parent) else None

		return self.auth if (self.auth is not None) else inherited

	def find_middlewares (self) -> list:
		"""Returns the middlewares of the group, after the ones that it inherits."""
		inherited = self.parent.find_middlewares () if (self.parent) else []

		return [*inherited, *self.middlewares]
