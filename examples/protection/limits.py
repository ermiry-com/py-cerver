"""A service with limits for its clients and a health listener for the check of its container.

	python3 examples/protection/limits.py
	curl -i http://localhost:8080/api/reports
	curl -i http://localhost:8081/health
	curl -i http://localhost:8081/ready

The health is answered also when every handler is busy, so the check of the container is:

HEALTHCHECK CMD python3 -c "import urllib.request; urllib.request.urlopen ('http://127.0.0.1:8081/health', timeout=2)"
"""

import os
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_limiter_create
from cerver.http import http_cerver_set_health_listener
from cerver.http import http_cerver_set_limiter
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_limiter_set_max_concurrent
from cerver.http import http_limiter_set_rate

SERVICE_NAME = "limits"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

HEALTH_PORT = int (os.environ.get ("HEALTH_PORT", 8081))

# each client: 20 requests in a second, and up to 40 at once
CLIENT_REQUESTS = 20
CLIENT_MILLISECONDS = 1000
CLIENT_BURST = 40

# the reports use a lot of memory, so only two of them run at the same time
MAX_REPORTS = 2
REPORT_ITEMS = 1000

def service_create () -> int:
	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)
	http_cerver = http_cerver_get (service)

	http_cerver_set_health_listener (http_cerver, None, HEALTH_PORT)

	clients = http_cerver_limiter_create (http_cerver, b"clients")
	http_limiter_set_rate (clients, CLIENT_REQUESTS, CLIENT_MILLISECONDS, CLIENT_BURST)
	http_cerver_set_limiter (http_cerver, clients)

	reports = http_cerver_limiter_create (http_cerver, b"reports")
	http_limiter_set_max_concurrent (reports, MAX_REPORTS)

	api = http_group (http_cerver, "api")

	@api.get ("/reports", limiter=reports)
	@http_json
	def reports_handler (http_receive, request):
		return {"total": sum (range (REPORT_ITEMS))}

	return service

def main () -> int:
	cerver_init ()

	result = cerver_run (service_create ())

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
