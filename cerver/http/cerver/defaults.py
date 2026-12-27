"""The headers that an HTTP cerver adds to every response: Date and X-Request-Id."""

from ctypes import c_void_p, c_bool

from ...lib import lib_function

__all__ = [
	"HTTP_CERVER_DEFAULT_DATE_HEADER", "HTTP_CERVER_DEFAULT_REQUEST_ID", "HTTP_CERVER_DEFAULT_TRACE_CONTEXT",
	"http_cerver_set_date_header", "http_cerver_set_request_id", "http_cerver_set_trace_context"
]

HTTP_CERVER_DEFAULT_DATE_HEADER = True
HTTP_CERVER_DEFAULT_REQUEST_ID = False
HTTP_CERVER_DEFAULT_TRACE_CONTEXT = False

http_cerver_set_date_header = lib_function (
	"http_cerver_set_date_header", [c_void_p, c_bool], None,
	"""Sets if every response has a Date header.

	Args:
		http_cerver: The HttpCerver.
		date_header: True (the default) to add it.
	"""
)

http_cerver_set_request_id = lib_function (
	"http_cerver_set_request_id", [c_void_p, c_bool], None,
	"""Identifies every request with its valid X-Request-Id or a new UUID v4, echoed in the response.

	Args:
		http_cerver: The HttpCerver.
		request_id: True to identify them, False by default.
	"""
)

http_cerver_set_trace_context = lib_function (
	"http_cerver_set_trace_context", [c_void_p, c_bool], None,
	"""Reads the traceparent of every request, the W3C Trace Context (since cerver 2.1b-41).

	The trace id of a request is returned by http_request_get_trace_id () and it goes in the log in JSON, see
	cerver_log_set_format ().

	Args:
		http_cerver: The HttpCerver.
		trace_context: True to read it, False by default.
	"""
)
