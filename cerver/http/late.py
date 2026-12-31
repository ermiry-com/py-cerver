"""The time of a request inside of an async handler: what it awaits ends with it."""

import asyncio
from typing import Any, Awaitable

from .cerver.receive import http_receive_time_left
from .results import HttpError
from .status import HTTP_STATUS_SERVICE_UNAVAILABLE

__all__ = [
	"HTTP_LATE_ERROR",
	"HttpLate",
	"http_in_time"
]

HTTP_LATE_ERROR = {"error": "Service unavailable!"}

# like the one of cerver for a request whose time ended before its handler
HTTP_LATE_HEADERS = {"Retry-After": 1}

# cerver counts the time in milliseconds, the last one is not left
HTTP_LATE_SECONDS = 0.001

class HttpLate (HttpError):
	"""The time of a request ended while its handler awaited; http_json answers it with 503 and a Retry-After."""

	def __init__ (self):
		super ().__init__ (HTTP_STATUS_SERVICE_UNAVAILABLE, HTTP_LATE_ERROR, HTTP_LATE_HEADERS)

async def http_in_time (http_receive: Any, awaitable: Awaitable) -> Any:
	"""Awaits something with the time that the request has left (http_endpoint_set_timeout ()), and cancels it when it ends.

	Example:
		@api.get ("/report", timeout=2000)
		@http_json
		async def report (http_receive, request):
			return await http_in_time (http_receive, report_load ())

	Args:
		http_receive: What the async handler got.
		awaitable: What it awaits.

	Returns:
		What it returned.

	Raises:
		HttpLate: If the time ended first. A handler without http_json answers it by itself.
	"""
	left = http_receive_time_left (http_receive)

	try:
		return await asyncio.wait_for (awaitable, left)

	# before Python 3.11 it is not the TimeoutError of the language
	except (asyncio.TimeoutError, TimeoutError) as error:
		# the one of what was awaited, that had time left
		if ((left is None) or (http_receive_time_left (http_receive) > HTTP_LATE_SECONDS)):
			raise

		raise HttpLate () from error
