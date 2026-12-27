"""The handler of every route: it validates the data of the request with its schemas, builds the
job of its controller, runs it and answers its result or its error, so a controller never touches
the request or the response.
"""

import functools
from typing import Callable

from bson import ObjectId
from pymongo.errors import PyMongoError

from cerver.http import HTTP_STATUS_OK
from cerver.http import HttpJson, HttpResult, http_json_log_error
from cerver.http import http_body, http_query, http_response
from cerver.http import http_receive_get_cerver
from cerver.http import http_get_params_dict
from cerver.http import http_request_get_decoded_json

from auth import caller_get
from errors import SERVICE_ERROR_BAD_REQUEST, SERVICE_ERROR_NOT_FOUND, SERVICE_ERROR_UNAVAILABLE
from errors import ServiceError

json_handler = HttpJson (on_error=http_json_log_error)

def job_create (http_receive, request, authenticated: bool, body, query) -> dict:
	"""The values of a request that a controller uses, its body and its query already as their schemas."""
	return {
		"cerver": http_receive_get_cerver (http_receive),
		"params": http_get_params_dict (request),
		"query": query,
		"body": body,
		"caller": caller_get (http_request_get_decoded_json (request)) if (authenticated) else None
	}

def job_reference (job: dict, name: str) -> ObjectId:
	"""Returns the id of a param of the path.

	Raises:
		ServiceError: SERVICE_ERROR_NOT_FOUND if it is not an id, also when its route does not type the param.
	"""
	value = job["params"].get (name)
	if ((value is None) or (not ObjectId.is_valid (value))):
		raise ServiceError (SERVICE_ERROR_NOT_FOUND)

	return ObjectId (value)

def service_errors (function: Callable) -> Callable:
	"""Returns a handler that answers what the service can not do as one of its errors, with its code.

	It lets the errors of the schemas of the route go on as they are, {"errors": {field: message}}: they are answered
	before the controller runs, and the document of the service describes them.
	"""
	@functools.wraps (function)
	def handler (http_receive, request):
		try:
			return function (http_receive, request)

		except (RecursionError, UnicodeError):
			# a JSON with thousands of levels, or a text that can not be encoded: valid for a parser, not for the service
			raise ServiceError (SERVICE_ERROR_BAD_REQUEST) from None

		except PyMongoError as error:
			# the reason is for the log, a client only gets that it can try again
			http_json_log_error (request, error)
			raise ServiceError (SERVICE_ERROR_UNAVAILABLE) from None

	return handler

def route_handler (
	controller: Callable [[dict], object], status: int = HTTP_STATUS_OK, authenticated: bool = True,
	body: type | None = None, query: type | None = None, response: type | None = None, once=None
) -> Callable:
	"""Returns the handler of a controller, that gets the job of a request and returns its result.

	Args:
		controller: A function (job) that returns what is answered as JSON, or raises a ServiceError.
		status: The status of its result.
		authenticated: False for a route without a token, its job has no caller.
		body: The HttpSchema of its JSON body: a field that it does not have is an error.
		query: The HttpSchema of its query.
		response: The HttpSchema of what it answers, for the document of the service.
		once: The HttpIdempotency of a route that a client can send again with the same Idempotency-Key.
	"""
	@functools.wraps (controller)
	def call (http_receive, request, body=None, query=None):
		return HttpResult (controller (job_create (http_receive, request, authenticated, body, query)), status)

	if (body is not None):
		call = http_body (body, strict=True) (call)

	if (query is not None):
		call = http_query (query) (call)

	if (response is not None):
		call = http_response (response, status=status) (call)

	answer = json_handler if (once is None) else HttpJson (on_error=http_json_log_error, once=once)

	return answer (service_errors (call))
