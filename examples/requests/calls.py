"""Calls to another service that never wait forever: a total time for each call with its retries, and a breaker that
answers at once while the other service is down.

	python3 examples/requests/calls.py
	curl -i http://localhost:8080/api/report          # calls /api/prices of the other service, here itself
	curl -i http://localhost:8080/api/report/slow     # 504: the other one takes longer than the time of the call

	PRICES_URL=http://localhost:9 python3 examples/requests/calls.py
	curl -i http://localhost:8080/api/report          # 502, and after some of them the breaker answers at once
"""

import os
import sys
import time

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_STATUS_BAD_GATEWAY, HTTP_STATUS_GATEWAY_TIMEOUT, HTTP_STATUS_SERVICE_UNAVAILABLE
from cerver.http import HttpError, ServiceClient, ServiceError, ServiceTimeout, ServiceUnavailable
from cerver.http import http_cerver_configuration, http_cerver_get, http_cerver_set_request_id, http_group, http_json

SERVICE_NAME = "calls"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

SLOW_SECONDS = 2

# one client for each service, shared by every thread; the time is of the whole call, with its retries
prices = ServiceClient (
	os.environ.get ("PRICES_URL", f"http://127.0.0.1:{SERVICE_PORT}"), timeout=1, connect_timeout=0.5, retries=2
)

def prices_get (request: int, path: str) -> dict:
	"""Calls the other service, and answers its failures as what they are for who called this one."""
	try:
		# the id of the request and its traceparent go with the call, the token of the user does not
		response = prices.get (path, request=request)

	except ServiceTimeout as error:
		raise HttpError (HTTP_STATUS_GATEWAY_TIMEOUT, {"error": "The prices took too long!"}) from error

	except ServiceUnavailable as error:
		raise HttpError (HTTP_STATUS_SERVICE_UNAVAILABLE, {"error": "The prices are down!"}, {"Retry-After": 10}) from error

	except ServiceError as error:
		raise HttpError (HTTP_STATUS_BAD_GATEWAY, {"error": "The prices could not be reached!"}) from error

	if (not response.ok ()):
		raise HttpError (HTTP_STATUS_BAD_GATEWAY, {"error": "The prices failed!"})

	return response.json ()

def register (http_cerver: int) -> None:
	http_cerver_set_request_id (http_cerver, True)

	api = http_group (http_cerver, "api")

	@api.get ("/report")
	@http_json
	def report (http_receive, request):
		return {"report": "monthly", "prices": prices_get (request, "/api/prices")}

	@api.get ("/report/slow")
	@http_json
	def report_slow (http_receive, request):
		return {"report": "monthly", "prices": prices_get (request, "/api/prices/slow")}

	# the other service
	@api.get ("/prices")
	@http_json
	def prices_all (http_receive, request):
		return {"chair": 120.5, "table": 300}

	@api.get ("/prices/slow")
	@http_json
	def prices_slow (http_receive, request):
		time.sleep (SLOW_SECONDS)
		return {}

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT, n_threads=8)
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
