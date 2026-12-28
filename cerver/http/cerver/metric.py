"""The metrics of the application: counters, gauges and histograms that the cerver serves with its own ones (since
cerver 2.1b-41).

A series is created before cerver_start (), and its value changes from any thread. The cerver releases it: a thread of the
application that changes one, or that reads them with http_cerver_metrics (), has to end before cerver_teardown ().
cerver_run () calls it by itself: a function in cerver_releases gets the cerver before it is released, and can end the
thread there.
"""

from ctypes import POINTER, c_char_p, c_double, c_uint, c_void_p
from typing import Iterable

from ...lib import lib_c_string, lib_function

__all__ = [
	"HTTP_METRICS_MAX", "HTTP_METRIC_NAME_LENGTH", "HTTP_METRIC_VALUE_LENGTH", "HTTP_METRIC_HELP_LENGTH",
	"HTTP_METRIC_BUCKETS_MAX",
	"http_cerver_metric_counter", "http_cerver_metric_gauge", "http_cerver_metric_histogram",
	"http_metric_add", "http_metric_set", "http_metric_observe",
	"http_metric_counter", "http_metric_gauge", "http_metric_histogram"
]

# the most series of a cerver
HTTP_METRICS_MAX = 256

# the longest name of a series or of its label, the longest value of its label and the longest help
HTTP_METRIC_NAME_LENGTH = 128
HTTP_METRIC_VALUE_LENGTH = 256
HTTP_METRIC_HELP_LENGTH = 512

# the most bounds of a histogram
HTTP_METRIC_BUCKETS_MAX = 64

http_cerver_metric_counter = lib_function (
	"http_cerver_metric_counter", [c_void_p, c_char_p, c_char_p, c_char_p, c_char_p], c_void_p,
	"""Creates a counter, a value that only goes up.

	Args:
		http_cerver: The HttpCerver.
		name: Its name, as bytes, like b"orders_total"; it can not start with cerver_.
		help: What it measures, as bytes, b"" for none.
		label: The name of its label, as bytes, None without one.
		value: The value of its label, as bytes, None without a label.

	Returns:
		The HttpMetric, that belongs to the cerver; None with an error in the log: a text that is not valid, a series
		that exists, a name with another type, HTTP_METRICS_MAX series, or a cerver that already started.
	"""
)

http_cerver_metric_gauge = lib_function (
	"http_cerver_metric_gauge", [c_void_p, c_char_p, c_char_p, c_char_p, c_char_p], c_void_p,
	"""Creates a gauge, a value that goes up and down.

	Args:
		http_cerver: The HttpCerver.
		name: Its name, as bytes.
		help: What it measures, as bytes, b"" for none.
		label: The name of its label, as bytes, None without one.
		value: The value of its label, as bytes, None without a label.

	Returns:
		The HttpMetric, None like http_cerver_metric_counter ().
	"""
)

http_cerver_metric_histogram = lib_function (
	"http_cerver_metric_histogram",
	[c_void_p, c_char_p, c_char_p, c_char_p, c_char_p, POINTER (c_double), c_uint], c_void_p,
	"""Creates a histogram, that counts the values up to each bound and adds them; see http_metric_histogram ().

	Args:
		http_cerver: The HttpCerver.
		name: Its name, as bytes.
		help: What it measures, as bytes, b"" for none.
		label: The name of its label, as bytes, None without one.
		value: The value of its label, as bytes, None without a label.
		bounds: An array of c_double with the bounds, finite and ascending; they are copied.
		n_bounds: How many they are, from 1 to HTTP_METRIC_BUCKETS_MAX.

	Returns:
		The HttpMetric, None like http_cerver_metric_counter () and when its bounds are not valid.
	"""
)

http_metric_add = lib_function (
	"http_metric_add", [c_void_p, c_double], None,
	"""Adds to a counter or to a gauge, from any thread.

	Args:
		metric: The HttpMetric, None or a histogram is ignored.
		value: What is added; one that is not finite is ignored, and a negative one in a counter too.
	"""
)

http_metric_set = lib_function (
	"http_metric_set", [c_void_p, c_double], None,
	"""Sets the value of a gauge, from any thread.

	Args:
		metric: The HttpMetric, None or another type is ignored.
		value: The value, one that is not finite is ignored.
	"""
)

http_metric_observe = lib_function (
	"http_metric_observe", [c_void_p, c_double], None,
	"""Counts a value in a histogram, from any thread.

	Args:
		metric: The HttpMetric, None or another type is ignored.
		value: The value, one that is not finite is ignored.
	"""
)

def http_metric_counter (
	http_cerver: int, name: str, help: str = "", label: str | None = None, value: str | None = None
) -> int | None:
	"""Creates a counter with texts of Python, see http_cerver_metric_counter ().

	Example:
		orders = http_metric_counter (http_cerver, "orders_total", "The orders that were created")

		http_metric_add (orders, 1)

	Returns:
		The HttpMetric, None when cerver did not create it: its error is in the log.
	"""
	return http_cerver_metric_counter (
		http_cerver, lib_c_string (name), lib_c_string (help), lib_c_string (label), lib_c_string (value)
	)

def http_metric_gauge (
	http_cerver: int, name: str, help: str = "", label: str | None = None, value: str | None = None
) -> int | None:
	"""Creates a gauge with texts of Python, see http_cerver_metric_gauge ().

	Returns:
		The HttpMetric, None when cerver did not create it: its error is in the log.
	"""
	return http_cerver_metric_gauge (
		http_cerver, lib_c_string (name), lib_c_string (help), lib_c_string (label), lib_c_string (value)
	)

def http_metric_histogram (
	http_cerver: int, name: str, bounds: Iterable [float], help: str = "",
	label: str | None = None, value: str | None = None
) -> int | None:
	"""Creates a histogram with texts and a list of Python, see http_cerver_metric_histogram ().

	Example:
		seconds = http_metric_histogram (http_cerver, "report_seconds", [0.1, 0.5, 1, 5], "How long a report takes")

		http_metric_observe (seconds, 0.32)

	Args:
		http_cerver: The HttpCerver.
		name: Its name.
		bounds: The bounds, finite and ascending, from 1 to HTTP_METRIC_BUCKETS_MAX of them; the one of +Inf is always
			added.
		help: What it measures.
		label: The name of its label.
		value: The value of its label.

	Returns:
		The HttpMetric, None when cerver did not create it: its error is in the log.
	"""
	values = [float (bound) for bound in bounds]
	array = (c_double * len (values)) (*values)

	return http_cerver_metric_histogram (
		http_cerver, lib_c_string (name), lib_c_string (help), lib_c_string (label), lib_c_string (value),
		array, len (values)
	)
