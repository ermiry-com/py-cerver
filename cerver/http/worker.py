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

def retained_check (retained: list) -> None:
	"""Forgets the requests that already ended, and logs once the ones that can not: a view of their body is in use.

	Args:
		retained: The requests whose handler left a view, with the time and their routes. Any thread can check it.
	"""
	pending = []
	while (retained):
		try:
			context, since, route = retained.pop ()

		# another thread took the last one
		except IndexError:
			break

		if ((context.views) and (monotonic () - since >= RETAINED_SECONDS)):
			logger.warning (
				"%s %s left a view of its body in use after it ended: its request waits for it, use body_copy ()",
				route.method, route.path
			)

		elif (context.views):
			pending.append ((context, since, route))

	retained.extend (pending)

def worker_take (queue: Queue, previous: HttpContext | None) -> Any:
	"""Sends the response of a request and takes the next one, an error of it does not end the thread.

	Args:
		queue: Where the requests wait.
		previous: The context that was handled, None without one.

	Returns:
		The next context, None when there is none yet, or False when the queue is closed.
	"""
	context = None
	try:
		context = queue.exchange (previous, TAKE_MILLISECONDS)

	except Exception:
		with suppress (Exception):
			logger.exception ("a request could not be taken")

	return context

def worker_run (queue: Queue, routes: list, retained: list) -> None:
	"""Takes requests until the queue is closed.

	Args:
		queue: Where they wait.
		routes: The routes, by the index that their contexts have.
		retained: Where the requests that ended with a view of their body alive are left, with the time.
	"""
	previous = None
	checked = monotonic ()

	while ((context := worker_take (queue, previous)) is not False):
		ended, previous = previous, context

		try:
			if ((ended is not None) and (ended.views)):
				retained.append ((ended, monotonic (), routes[ended.route]))

			# the request is not kept by this thread while it handles another one
			ended = None

			if ((retained) and (monotonic () - checked >= CHECK_SECONDS)):
				checked = monotonic ()
				retained_check (retained)

			if (context is not None):
				route_run (routes[context.route], context)

		# what is left are the failures of the log, and of the answer of an error: cerver answers the request
		except BaseException:
			with suppress (BaseException):
				traceback.print_exc ()
