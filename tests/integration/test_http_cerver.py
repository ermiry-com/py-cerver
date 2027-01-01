"""The configuration of a real HTTP cerver, created and never started: the settings of every
part, the metrics, the HEAD and OPTIONS decorators and the routes of the first API.
"""

import pytest
from unittest.mock import patch

from cerver import cerver_set_poll_send_timeout_milliseconds
from cerver import cerver_create_web, cerver_teardown, cerver_set_bind_address, cerver_set_ipv6_only
from cerver import cerver_set_overload_policy, cerver_set_drain_policy, cerver_set_drain_timeout
from cerver import cerver_set_stop_accept_timeout
from cerver import cerver_set_stop_delay
from cerver import CERVER_OVERLOAD_POLICY_REJECT, CERVER_DRAIN_POLICY_REJECT
from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import CERVER_HANDLER_TYPE_THREADS
from cerver.http import http_cerver_get, http_cerver_configuration
from cerver.http import http_cerver_set_max_body_size, http_cerver_set_headers_timeout
from cerver.http import http_cerver_set_headers_timeout_milliseconds, http_cerver_set_request_timeout_milliseconds
from cerver.http import http_cerver_set_idle_timeout_milliseconds, http_cerver_set_half_close_is_gone
from cerver.http import http_cerver_set_send_timeout_milliseconds
from cerver.http import http_cerver_get_send_pressure_cuts
from cerver.http import http_cerver_get_send_pressure_min_rate, http_cerver_set_send_pressure_min_rate
from cerver.http import http_cerver_get_send_pressure_relief, http_cerver_set_send_pressure_relief
from cerver.http import http_stage_label, http_abort_reason_label, http_client_state_to_string
from cerver.http import HTTP_STAGES, HTTP_STAGE_UPLOAD, HTTP_ABORT_REASON_RESET, HTTP_CLIENT_STATE_CLOSED
from cerver.http import http_cerver_set_request_id, http_cerver_set_date_header
from cerver.http import http_cerver_set_trusted_proxies, http_cerver_add_trusted_proxy
from cerver.http import HTTP_TRUSTED_PROXIES_LIST, http_proxy_is_trusted
from cerver.http import http_cerver_set_compression_level, http_cerver_set_compression_min_size
from cerver.http import http_cerver_add_origin_to_whitelist, http_cerver_enable_admin_routes
from cerver.http import http_cerver_metrics, http_cerver_routes_compile, http_cerver_routes_json
from cerver.http import http_cerver_set_uploads_path, http_cerver_generate_uploads_path
from cerver.http import http_create_route, http_create_child_route, REQUEST_METHOD_GET
from cerver.http import http_handler, HttpGroup, http_group
from cerver.http import HttpOpenApi
from cerver.http import http_openapi
from cerver.http import REQUEST_METHOD_QUERY, REQUEST_METHOD_PROPFIND, REQUEST_METHOD_MSEARCH
from cerver.http import http_cerver_set_parser_lenient, http_parser_lenient_to_string, http_parser_lenient_description
from cerver.http import http_cerver_get_parser_lenient
from cerver.http import HTTP_PARSER_LENIENT_VERSION, HTTP_PARSER_LENIENT_HEADERS, HTTP_PARSER_LENIENT_NONE
from cerver.http import http_cerver_set_max_header_size, http_cerver_set_max_url_size
from cerver.http import http_cerver_set_headers_timeout_milliseconds, http_cerver_set_idle_timeout_milliseconds
from cerver.http import http_cerver_set_half_close_is_gone
from cerver.http import http_stage_to_string, http_stage_label, HTTP_STAGE_REQUEST_LINE
from cerver.http import http_abort_reason_label, HTTP_ABORT_REASON_RESET
from cerver.http import http_client_state_to_string, HTTP_CLIENT_STATE_CONNECTED
from cerver.http import http_cerver_set_keep_alive, http_cerver_set_keep_alive_timeout
from cerver.http import http_cerver_set_keep_alive_timeout_milliseconds, http_cerver_set_keep_alive_requests
from cerver.http import HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT, HTTP_CERVER_DEFAULT_KEEP_ALIVE_REQUESTS
from cerver.http import HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT_MILLISECONDS, HTTP_MILLISECONDS_PER_SECOND
from cerver.http import http_cerver_set_keep_alive_follow
from cerver.http import HTTP_CERVER_DEFAULT_KEEP_ALIVE_FOLLOW, HTTP_CERVER_KEEP_ALIVE_FOLLOW_SHORT
from cerver.http import http_cerver_set_keep_alive_pool_read, HTTP_CERVER_DEFAULT_KEEP_ALIVE_POOL_READ
from cerver.http.cerver import server

pytestmark = [pytest.mark.integration]

CERVER_NAME = b"pycerver-configuration-test"
CERVER_PORT = 5997
CERVER_CONNECTION_QUEUE = 4

MAX_BODY_SIZE = 1 << 20
HEADERS_TIMEOUT = 8

# milliseconds
HEADERS_TIMEOUT_MILLISECONDS = 1500
REQUEST_TIMEOUT_MILLISECONDS = 4500
IDLE_TIMEOUT_MILLISECONDS = 250
SEND_TIMEOUT_MILLISECONDS = 750

# the bytes per second of a client that keeps its thread, the one that is set does not fit in 32 bits
SEND_PRESSURE_DEFAULT_MIN_RATE = 8192
SEND_PRESSURE_MIN_RATE = 1 << 33

COMPRESSION_LEVEL = 4
COMPRESSION_MIN_SIZE = 1 << 9
POLL_SEND_MILLISECONDS = 4000
DRAIN_TIMEOUT = 2
STOP_DELAY_MILLISECONDS = 1500
STOP_ACCEPT_MILLISECONDS = 500

# secs, more than the 60 that a proxy keeps its connections
KEEP_ALIVE_TIMEOUT = 75
KEEP_ALIVE_TIMEOUT_MILLISECONDS = 2500
KEEP_ALIVE_REQUESTS = 2048

def _handler (http_receive, request):
	return None

@pytest.fixture
def cerver ():
	cerver = cerver_create_web (CERVER_NAME, CERVER_PORT, CERVER_CONNECTION_QUEUE)

	yield cerver

	cerver_teardown (cerver)

def _endpoints (http_cerver) -> set:
	http_cerver_routes_compile (http_cerver)
	return {(endpoint["method"], endpoint["path"]) for endpoint in http_cerver_routes_json (http_cerver)["endpoints"]}

class TestConfiguration:

	def test_cerver_settings (self, cerver):
		assert cerver_set_bind_address (cerver, b"::1") == 0
		assert cerver_set_bind_address (cerver, b"not an ip") == 1
		cerver_set_ipv6_only (cerver, True)
		cerver_set_poll_send_timeout_milliseconds (cerver, POLL_SEND_MILLISECONDS)
		cerver_set_overload_policy (cerver, CERVER_OVERLOAD_POLICY_REJECT)
		cerver_set_drain_policy (cerver, CERVER_DRAIN_POLICY_REJECT)
		cerver_set_drain_timeout (cerver, DRAIN_TIMEOUT)
		cerver_set_stop_delay (cerver, STOP_DELAY_MILLISECONDS)
		cerver_set_stop_accept_timeout (cerver, STOP_ACCEPT_MILLISECONDS)

	def test_http_settings (self, cerver):
		http_cerver = http_cerver_get (cerver)

		http_cerver_set_max_body_size (http_cerver, MAX_BODY_SIZE)
		http_cerver_set_headers_timeout (http_cerver, HEADERS_TIMEOUT)
		http_cerver_set_request_id (http_cerver, True)
		http_cerver_set_date_header (http_cerver, False)
		http_cerver_set_compression_level (http_cerver, COMPRESSION_LEVEL)
		http_cerver_set_compression_min_size (http_cerver, COMPRESSION_MIN_SIZE)
		http_cerver_set_uploads_path (http_cerver, b"/tmp/pycerver-uploads")
		http_cerver_generate_uploads_path (http_cerver, "/tmp/pycerver-uploads-%s")
		http_cerver_enable_admin_routes (http_cerver, True)

		assert http_cerver_add_origin_to_whitelist (http_cerver, b"https://app.example.com") == 0

	def test_trusted_proxies (self, cerver):
		http_cerver = http_cerver_get (cerver)

		http_cerver_set_trusted_proxies (http_cerver, HTTP_TRUSTED_PROXIES_LIST)
		assert http_cerver_add_trusted_proxy (http_cerver, b"10.0.0.0/8") == 0

		assert http_proxy_is_trusted (http_cerver, b"10.1.1.1", 8)
		assert not http_proxy_is_trusted (http_cerver, b"11.1.1.1", 8)

	def test_timeouts_in_milliseconds (self, cerver):
		http_cerver = http_cerver_get (cerver)

		http_cerver_set_headers_timeout_milliseconds (http_cerver, HEADERS_TIMEOUT_MILLISECONDS)
		http_cerver_set_request_timeout_milliseconds (http_cerver, REQUEST_TIMEOUT_MILLISECONDS)
		http_cerver_set_idle_timeout_milliseconds (http_cerver, IDLE_TIMEOUT_MILLISECONDS)
		http_cerver_set_send_timeout_milliseconds (http_cerver, SEND_TIMEOUT_MILLISECONDS)
		http_cerver_set_half_close_is_gone (http_cerver, False)

	def test_send_pressure (self, cerver):
		http_cerver = http_cerver_get (cerver)

		# the relief is off until the application turns it on
		assert http_cerver_get_send_pressure_relief (http_cerver) is False
		http_cerver_set_send_pressure_relief (http_cerver, True)
		assert http_cerver_get_send_pressure_relief (http_cerver) is True

		assert http_cerver_get_send_pressure_min_rate (http_cerver) == SEND_PRESSURE_DEFAULT_MIN_RATE
		http_cerver_set_send_pressure_min_rate (http_cerver, SEND_PRESSURE_MIN_RATE)
		assert http_cerver_get_send_pressure_min_rate (http_cerver) == SEND_PRESSURE_MIN_RATE
		http_cerver_set_send_pressure_min_rate (http_cerver, 0)
		assert http_cerver_get_send_pressure_min_rate (http_cerver) == SEND_PRESSURE_DEFAULT_MIN_RATE

		assert http_cerver_get_send_pressure_cuts (http_cerver) == 0

		# nothing is done without a cerver
		http_cerver_set_send_pressure_relief (None, True)
		http_cerver_set_send_pressure_min_rate (None, SEND_PRESSURE_MIN_RATE)
		assert http_cerver_get_send_pressure_relief (None) is False
		assert http_cerver_get_send_pressure_min_rate (None) == 0
		assert http_cerver_get_send_pressure_cuts (None) == 0

	def test_keep_alive (self, cerver):
		http_cerver = http_cerver_get (cerver)

		assert HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT == 128
		assert HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT_MILLISECONDS == 128 * HTTP_MILLISECONDS_PER_SECOND
		assert HTTP_CERVER_DEFAULT_KEEP_ALIVE_REQUESTS == 1024

		http_cerver_set_keep_alive (http_cerver, True)
		http_cerver_set_keep_alive (http_cerver, False)
		http_cerver_set_keep_alive_timeout (http_cerver, KEEP_ALIVE_TIMEOUT)
		http_cerver_set_keep_alive_timeout_milliseconds (http_cerver, KEEP_ALIVE_TIMEOUT_MILLISECONDS)
		http_cerver_set_keep_alive_requests (http_cerver, KEEP_ALIVE_REQUESTS)

		# a thread does not look for the next request of its connection until the cerver asks for it
		assert HTTP_CERVER_DEFAULT_KEEP_ALIVE_FOLLOW == 0
		assert HTTP_CERVER_KEEP_ALIVE_FOLLOW_SHORT == 64

		http_cerver_set_keep_alive_follow (http_cerver, HTTP_CERVER_KEEP_ALIVE_FOLLOW_SHORT)
		http_cerver_set_keep_alive_follow (http_cerver, HTTP_CERVER_DEFAULT_KEEP_ALIVE_FOLLOW)
		http_cerver_set_keep_alive_follow (None, HTTP_CERVER_KEEP_ALIVE_FOLLOW_SHORT)

		# the threads of the pools read the next request of an idle connection unless the cerver says no
		assert HTTP_CERVER_DEFAULT_KEEP_ALIVE_POOL_READ is True

		http_cerver_set_keep_alive_pool_read (http_cerver, False)
		http_cerver_set_keep_alive_pool_read (http_cerver, HTTP_CERVER_DEFAULT_KEEP_ALIVE_POOL_READ)
		http_cerver_set_keep_alive_pool_read (None, False)

		# nothing is done without a cerver
		http_cerver_set_keep_alive (None, True)
		http_cerver_set_keep_alive_timeout (None, KEEP_ALIVE_TIMEOUT)
		http_cerver_set_keep_alive_timeout_milliseconds (None, KEEP_ALIVE_TIMEOUT_MILLISECONDS)
		http_cerver_set_keep_alive_requests (None, KEEP_ALIVE_REQUESTS)

	def test_metrics (self, cerver):
		metrics = http_cerver_metrics (http_cerver_get (cerver))
		assert "cerver_info{version=" in metrics
		assert "cerver_http_request_duration_seconds" in metrics

	def test_gone_metrics (self, cerver):
		metrics = http_cerver_metrics (http_cerver_get (cerver))
		assert "cerver_http_failed_responses_total 0" in metrics
		assert 'cerver_http_aborted_requests_total{stage="upload",reason="reset"} 0' in metrics
		assert 'cerver_http_vanished_requests_total{stage="queued"} 0' in metrics

	def test_stage_names (self):
		assert HTTP_STAGES == 7
		assert http_stage_label (HTTP_STAGE_UPLOAD) == b"upload"
		assert http_abort_reason_label (HTTP_ABORT_REASON_RESET) == b"reset"
		assert http_client_state_to_string (HTTP_CLIENT_STATE_CLOSED) == b"Closed"

	def test_service_configuration (self):
		service = http_cerver_configuration ("configuration", port=CERVER_PORT + 1)
		assert service
		cerver_teardown (service)

	@pytest.mark.parametrize ("options, expected", [
		({}, CERVER_HANDLER_TYPE_EVENTS),
		({"handler_type": CERVER_HANDLER_TYPE_THREADS}, CERVER_HANDLER_TYPE_THREADS)
	])
	def test_service_handler_type (self, options, expected):
		with patch.object (server, "cerver_set_handler_type") as handler_type_set:
			service = http_cerver_configuration ("configuration", port=CERVER_PORT + 1, **options)

		handler_type_set.assert_called_once_with (service, expected)
		cerver_teardown (service)

	def test_parser_and_clients (self, cerver):
		http_cerver = http_cerver_get (cerver)

		# the lenient flags of llhttp, the limits that are always active and the clients that leave
		http_cerver_set_parser_lenient (http_cerver, HTTP_PARSER_LENIENT_VERSION | HTTP_PARSER_LENIENT_HEADERS)
		assert http_cerver_get_parser_lenient (http_cerver) == (HTTP_PARSER_LENIENT_VERSION | HTTP_PARSER_LENIENT_HEADERS)
		http_cerver_set_parser_lenient (http_cerver, HTTP_PARSER_LENIENT_NONE)
		assert http_cerver_get_parser_lenient (http_cerver) == HTTP_PARSER_LENIENT_NONE
		http_cerver_set_max_header_size (http_cerver, 0)
		http_cerver_set_max_url_size (http_cerver, 0)
		http_cerver_set_headers_timeout_milliseconds (http_cerver, HEADERS_TIMEOUT)
		http_cerver_set_idle_timeout_milliseconds (http_cerver, HEADERS_TIMEOUT)
		http_cerver_set_half_close_is_gone (http_cerver, False)

	def test_names (self):
		assert http_parser_lenient_to_string (HTTP_PARSER_LENIENT_VERSION) == b"version"
		assert http_parser_lenient_description (HTTP_PARSER_LENIENT_VERSION) == b"any HTTP version"
		assert http_parser_lenient_to_string (HTTP_PARSER_LENIENT_NONE) == b"none"
		assert http_stage_to_string (HTTP_STAGE_REQUEST_LINE) == b"Request Line"
		assert http_stage_label (HTTP_STAGE_REQUEST_LINE) == b"request_line"
		assert http_abort_reason_label (HTTP_ABORT_REASON_RESET) == b"reset"
		assert http_client_state_to_string (HTTP_CLIENT_STATE_CONNECTED) == b"Connected"

class TestRoutes:

	def test_first_api_with_children (self, cerver):
		http_cerver = http_cerver_get (cerver)
		handler = http_handler (_handler)

		parent = http_create_route (http_cerver, REQUEST_METHOD_GET, "legacy", handler)
		http_create_child_route (parent, REQUEST_METHOD_GET, "child", handler)

		assert {("GET", "/legacy"), ("GET", "/legacy/child")} <= _endpoints (http_cerver)

	def test_head_and_options (self, cerver):
		http_cerver = http_cerver_get (cerver)
		api = http_group (http_cerver, "api/items", REQUEST_METHOD_GET, _handler)
		api.head ("probe") (_handler)
		api.options ("probe") (_handler)

		assert {("GET", "/api/items"), ("HEAD", "/api/items/probe"), ("OPTIONS", "/api/items/probe")} <= _endpoints (http_cerver)

	def test_the_admin_routes_are_under_the_route_of_the_document (self, cerver):
		http_cerver = http_cerver_get (cerver)
		http_cerver_enable_admin_routes (http_cerver, True)

		http_group (http_cerver, "api").get ("items") (_handler)
		http_openapi (http_cerver, "api/openapi.json", title="Items", version="1.0")

		assert {("GET", "/api/openapi.json"), ("GET", "/api/openapi.json/cerver/metrics")} <= _endpoints (http_cerver)

	def test_the_document_of_a_group_does_not_move_the_admin_routes (self, cerver):
		http_cerver = http_cerver_get (cerver)
		http_cerver_enable_admin_routes (http_cerver, True)

		document = HttpOpenApi (http_cerver, "Items", "1.0")
		http_group (http_cerver, "api").get ("openapi.json") (document.json (document.handle))

		assert {("GET", "/api/openapi.json"), ("GET", "/api/cerver/metrics")} <= _endpoints (http_cerver)

	def test_group_class_root (self, cerver):
		api = HttpGroup.create (http_cerver_get (cerver), "api/root")
		assert api.root (REQUEST_METHOD_GET, _handler)

	def test_methods_of_llhttp (self, cerver):
		http_cerver = http_cerver_get (cerver)
		api = http_group (http_cerver, "api/dav", REQUEST_METHOD_GET, _handler)
		api.route (REQUEST_METHOD_PROPFIND, "files") (_handler)
		api.route (REQUEST_METHOD_QUERY, "search") (_handler)
		api.route (REQUEST_METHOD_MSEARCH, "devices") (_handler)

		assert {
			("PROPFIND", "/api/dav/files"), ("QUERY", "/api/dav/search"), ("M-SEARCH", "/api/dav/devices")
		} <= _endpoints (http_cerver)
