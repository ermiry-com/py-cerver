"""The errors of the service: each one has its code, its status and the message that a client gets.

The data of a request that is not valid is not one of them: it is answered with 400 and {"errors": {field: message}},
by the schemas of the routes and by errors_check ().
"""

from cerver.http import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_UNAUTHORIZED, HTTP_STATUS_FORBIDDEN
from cerver.http import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_CONFLICT, HTTP_STATUS_SERVICE_UNAVAILABLE
from cerver.http import HttpError

SERVICE_ERROR_BAD_REQUEST = 1
SERVICE_ERROR_UNAUTHORIZED = 2
SERVICE_ERROR_FORBIDDEN = 3
SERVICE_ERROR_NOT_FOUND = 4
SERVICE_ERROR_CONFLICT = 5
SERVICE_ERROR_UNAVAILABLE = 6

SERVICE_ERRORS = {
	SERVICE_ERROR_BAD_REQUEST: (HTTP_STATUS_BAD_REQUEST, "Bad request!"),
	SERVICE_ERROR_UNAUTHORIZED: (HTTP_STATUS_UNAUTHORIZED, "Unauthorized!"),
	SERVICE_ERROR_FORBIDDEN: (HTTP_STATUS_FORBIDDEN, "Forbidden!"),
	SERVICE_ERROR_NOT_FOUND: (HTTP_STATUS_NOT_FOUND, "Not found!"),
	SERVICE_ERROR_CONFLICT: (HTTP_STATUS_CONFLICT, "Conflict!"),
	SERVICE_ERROR_UNAVAILABLE: (HTTP_STATUS_SERVICE_UNAVAILABLE, "Service unavailable!")
}

class ServiceError (HttpError):
	"""An error of the service, raised by a controller at any depth and answered by the handler of its route.

	Attributes:
		code: A SERVICE_ERROR_* value.
	"""

	def __init__ (self, code: int):
		status, message = SERVICE_ERRORS[code]

		super ().__init__ (status, {"error": message, "code": code})

		self.code = code

def errors_check (errors: dict) -> None:
	"""Raises the bad request of the fields that a controller rejected, like the schemas of the routes do."""
	if (errors):
		raise HttpError (HTTP_STATUS_BAD_REQUEST, {"errors": errors})
