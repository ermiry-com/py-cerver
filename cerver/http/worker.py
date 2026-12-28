"""What a thread does with each request."""

import logging
import traceback
from contextlib import suppress
from time import monotonic
from types import AsyncGeneratorType
from types import GeneratorType
from typing import Any

from ..native import Context as HttpContext
from ..native import Queue

from .errors import HttpError
from .routes import HttpRoute

logger = logging.getLogger ("cerver")

# the milliseconds that a thread waits before it looks again
TAKE_MILLISECONDS = 1000

# the seconds between the checks of the bodies in use, and the ones after which one is logged
CHECK_SECONDS = 1
RETAINED_SECONDS = 30

# what a method returns when its call did not run it, with the ones that have __await__
DEFERRED_TYPES = (AsyncGeneratorType, GeneratorType)

STATUS_UNAUTHORIZED = 401
STATUS_SERVER_ERROR = 500

MESSAGE_UNAUTHORIZED = "Failed to authenticate!"
MESSAGE_SERVER_ERROR = "Internal error!"

def context_answer (context: HttpContext, value: Any) -> None:
	"""Answers with what a handler returned: text, bytes or a value in JSON.

	Args:
		context: The context of the request.
		value: The value, not None.
	"""
	if (isinstance (value, str)):
		context.send_text (value)

	elif (isinstance (value, (bytes, bytearray, memoryview))):
		context.send_bytes (value)

	else:
		context.send_json (value)

def context_fail (context: HttpContext, status: int, message: str) -> None:
	"""Answers with an error, in the place of any response that was not sent yet."""
	context.reset ()
	context.send_json ({"error": message}, status)

def route_authenticate (route: HttpRoute, context: HttpContext) -> bool:
	"""Runs the authentication of a route, returns whether the request goes on."""
	if (route.auth is not None):
		context.user = route.auth (context)

		# it is not None, but it did not authenticate anybody yet
		if ((hasattr (type (context.user), "__await__")) or (isinstance (context.user, DEFERRED_TYPES))):
			context.user = None
			raise TypeError ("an authentication can not return a coroutine or a generator")

		if (((context.user is None) or (context.user is False)) and (not context.is_answered)):
			context_fail (context, STATUS_UNAUTHORIZED, MESSAGE_UNAUTHORIZED)

	return not context.is_answered

def route_run_methods (route: HttpRoute, context: HttpContext) -> None:
	"""Runs the middlewares and the handler of a route, until one of them answers."""
	for method in (*route.middlewares, route.handler):
		value = method (context)

		if ((value is not None) and (not context.is_answered)):
			context_answer (context, value)

		if (context.is_answered):
			break

	else:
		logger.error ("%s %s did not answer the request", route.method, route.path)
		context_fail (context, STATUS_SERVER_ERROR, MESSAGE_SERVER_ERROR)

def route_run (route: HttpRoute, context: HttpContext) -> None:
	"""Handles a request, the errors of its methods are answered: a SystemExit must not end the thread either.

	Args:
		route: The route of the request.
		context: Its context, that is answered when this returns.
	"""
	try:
		try:
			if (route_authenticate (route, context)):
				route_run_methods (route, context)

		except HttpError as error:
			context_fail (context, error.status, error.message)

	except BaseException:
		logger.exception ("%s %s failed", route.method, route.path)
		context_fail (context, STATUS_SERVER_ERROR, MESSAGE_SERVER_ERROR)
