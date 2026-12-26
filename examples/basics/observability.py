"""A service that tells how it works: its own metrics, the trace of each request, and its log in JSON.

	python3 examples/basics/observability.py
	curl -X POST http://localhost:8080/api/orders
	curl -i -H 'traceparent: 00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01' http://localhost:8080/api/broken
	curl http://localhost:8080/api/metrics

The metrics are for who operates the service: a real one answers them behind an authentication or in a private network.
"""

import os
import sys
import time

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_metrics
from cerver.http import http_cerver_set_request_id
from cerver.http import http_cerver_set_trace_context
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_metric_add
from cerver.http import http_metric_counter
from cerver.http import http_metric_histogram
from cerver.http import http_metric_observe
from cerver.http import http_request_get_trace_id_string
from cerver.utils import LOG_FORMAT_JSON
from cerver.utils import cerver_log_set_format
from cerver.utils import cerver_log_traceback

SERVICE_NAME = "observability"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

# in seconds, the orders that take more than the last one are only in the total
ORDER_BUCKETS = [0.01, 0.1, 1, 10]

def service_create () -> int:
	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)
	http_cerver = http_cerver_get (service)

	# with both, each message of the log in JSON says the request that wrote it
	http_cerver_set_request_id (http_cerver, True)
	http_cerver_set_trace_context (http_cerver, True)

	# the metrics are created before the cerver starts
	orders = http_metric_counter (http_cerver, "orders_total", "The orders that were created")
	seconds = http_metric_histogram (http_cerver, "order_seconds", ORDER_BUCKETS, "How long an order takes")

	api = http_group (http_cerver, "api")

	@api.post ("/orders")
	@http_json
	def order_create_handler (http_receive, request):
		start = time.monotonic ()

		http_metric_add (orders, 1)
		http_metric_observe (seconds, time.monotonic () - start)

		return {"created": True, "trace": http_request_get_trace_id_string (request)}

	@api.get ("/broken")
	@http_json
	def broken_handler (http_receive, request):
		try:
			raise RuntimeError ("the report failed")

		except RuntimeError:
			cerver_log_traceback (message="The report could not be made:")

		return {"done": False}

	@api.get ("/metrics")
	@http_json
	def metrics_handler (http_receive, request):
		return {"metrics": http_cerver_metrics (http_cerver)}

	return service

def main () -> int:
	cerver_log_set_format (LOG_FORMAT_JSON)

	cerver_init ()

	result = cerver_run (service_create ())

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
