"""The headers that a cerver adds to its responses, with two cervers in the process, and their max size."""

import pytest
import subprocess
import sys

from pathlib import Path

from cerver import cerver_set_handler_type
from cerver.http import HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE
from cerver.http import HTTP_HEADER_ACCESS_CONTROL_ALLOW_ORIGIN
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_cerver_add_responses_header
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_response_json_send
from cerver.http import http_send_response
from cerver.testing import HttpTestClient

from handler import handler_type

pytestmark = [pytest.mark.e2e]

NAMES = ("first", "second")
ROUTES = ("json", "send", "own")

DATA = {"name": "value"}

SIZE_SECONDS = 32

# a process has the size of its first cerver, and a test of another file can leave one alive: this one has its own process;
# the header fits in the default size, and not in the least one
SIZE_SCRIPT = """
import sys

from cerver import cerver_set_handler_type
from cerver.http import HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE
from cerver.http import HttpResult
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_max_response_headers_size
from cerver.http import http_group
from cerver.http import http_json
from cerver.testing import HttpTestClient

from handler import handler_type

LONG_VALUE = "v" * (HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE * 2)

def create (port):
	service = http_cerver_configuration ("size", port=port)
	cerver_set_handler_type (service, handler_type ())

	http_cerver = http_cerver_get (service)
	http_cerver_set_max_response_headers_size (http_cerver, int (sys.argv[1]))

	http_group (http_cerver, "api").get ("long") (http_json (
		lambda http_receive, request: HttpResult ({}, headers={"X-Long": LONG_VALUE})
	))

	return service

with HttpTestClient (create) as client:
	status = client.get ("/api/long").status

print (f"status {status}")
"""

def service_create (name: str, port: int) -> tuple:
	service = http_cerver_configuration (name, port=port)
	cerver_set_handler_type (service, handler_type ())

	return service, http_cerver_get (service)

class TestResponsesHeaders:

	def test_each_cerver_sends_its_own_headers (self):
		names = list (NAMES)

		def create (port: int) -> int:
			name = names.pop (0)
			service, http_cerver = service_create (name, port)
			http_cerver_add_responses_header (http_cerver, HTTP_HEADER_ACCESS_CONTROL_ALLOW_ORIGIN, name.encode ("utf-8"))

			api = http_group (http_cerver, "api")
			api.get ("json") (http_json (lambda http_receive, request: DATA))
			api.get ("send") (lambda http_receive, request: http_send_response (http_receive, HTTP_STATUS_OK, DATA))
			api.get ("own") (lambda http_receive, request: http_response_json_send (http_receive, HTTP_STATUS_OK, DATA))

			return service

		with HttpTestClient (create) as first, HttpTestClient (create) as second:
			for name, client in zip (NAMES, (first, second)):
				for route in ROUTES:
					response = client.get (f"/api/{route}")
					assert response.json () == DATA
					assert response.headers.get_all ("Access-Control-Allow-Origin") == [name], route

	@pytest.mark.parametrize ("size, status", [(0, 200), (HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE, 500)])
	def test_the_max_size (self, size, status):
		result = subprocess.run (
			[sys.executable, "-c", SIZE_SCRIPT, str (size)], cwd=Path (__file__).parent,
			capture_output=True, text=True, errors="replace", timeout=SIZE_SECONDS
		)

		assert result.returncode == 0, result.stdout + result.stderr
		assert f"status {status}" in result.stdout, result.stdout + result.stderr
