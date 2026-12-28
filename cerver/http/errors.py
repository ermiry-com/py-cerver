"""The errors of the applications."""

from ..native import HttpContextError

__all__ = ["HttpAppError", "HttpContextError", "HttpError"]

class HttpAppError (RuntimeError):
	"""An application that can not be configured, started or stopped."""

class HttpError (Exception):
	"""Ends a request from any depth of its handler, its middlewares or its authentication.

	The client gets the status with {"error": message}.
	"""

	def __init__ (self, status: int, message: object) -> None:
		"""Creates the error.

		Args:
			status: The status of the response, from 400 to 599.
			message: What the client reads, its text is taken.

		Raises:
			ValueError: If the status is not the one of an error.
		"""
		if ((status < 400) or (status > 599)):
			raise ValueError ("the status of an error goes from 400 to 599")

		# a text of a request can have what utf-8 can not
		self.message = str (message).encode ("utf-8", "replace").decode ("utf-8")
		self.status = status

		super ().__init__ (self.message)
