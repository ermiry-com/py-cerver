"""What cerver 2.1b-41 adds for who operates a service: the metrics of the application, the trace of a request, the
log in JSON, and the static files with their Cache-Control and their compressed copies."""

import gzip
import json
import pytest
from ctypes import byref
from ctypes import c_size_t

from cerver import cerver_broadcast_to_all_clients
from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_set_handler_type
from cerver.http import HTTP_METRIC_BUCKETS_MAX
from cerver.http import HTTP_STATIC_PATH_CACHE_CONTROL_SIZE
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_metrics
from cerver.http import http_cerver_set_http2
from cerver.http import http_cerver_set_request_id
from cerver.http import http_cerver_set_trace_context
from cerver.http import http_cerver_static_path_add
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_metric_add
from cerver.http import http_metric_counter
from cerver.http import http_metric_gauge
from cerver.http import http_metric_histogram
from cerver.http import http_metric_observe
from cerver.http import http_metric_set
from cerver.http import http_request_body_stream
from cerver.http import http_request_get_trace_id_string
from cerver.http import http_static_path_set_cache_control
from cerver.http import http_static_path_set_precompressed
from cerver.testing import HttpTestClient
from cerver.utils import LOG_FORMAT_JSON
from cerver.utils import LOG_FORMAT_TEXT
from cerver.utils import LOG_MESSAGE_SIZE
from cerver.utils import LOG_TRACEBACK_SIZE
from cerver.utils import cerver_log_set_format
from cerver.utils import cerver_log_traceback

from handler import handler_type
from test_http2_server import Http2Client

pytestmark = [pytest.mark.e2e]

TRACE_ID = "0af7651916cd43dd8448eb211c80319c"
TRACE = f"00-{TRACE_ID}-b7ad6b7169203331-01"

CACHE_CONTROL = "public, max-age=3600"

created = {}

@pytest.fixture (scope="module")
def client (tmp_path_factory):
	public = tmp_path_factory.mktemp ("public")
	(public / "app.js").write_text ("let app = 1;\n" * 64)
	(public / "app.js.gz").write_bytes (gzip.compress (("let app = 1;\n" * 64).encode ("utf-8")))
	(public / "plain.txt").write_text ("plain\n")

	def create_service (port: int) -> int:
		service = http_cerver_configuration ("observability", port=port, n_threads=4)
		cerver_set_handler_type (service, handler_type ())

		http_cerver = http_cerver_get (service)
		assert http_cerver_set_http2 (http_cerver, True) == 0

		http_cerver_set_request_id (http_cerver, True)
		http_cerver_set_trace_context (http_cerver, True)

		created["http_cerver"] = http_cerver
		created["orders"] = http_metric_counter (http_cerver, "orders_total", "The orders that were created")
		created["again"] = http_metric_counter (http_cerver, "orders_total", "The orders that were created")
		created["reserved"] = http_metric_counter (http_cerver, "cerver_orders_total")
		created["queue"] = http_metric_gauge (http_cerver, "queue_size", "The jobs that wait", "queue", "reports")
		created["seconds"] = http_metric_histogram (http_cerver, "report_seconds", [0.1, 0.5, 1, 5], "How long a report takes")
		created["unordered"] = http_metric_histogram (http_cerver, "other_seconds", [1, 0.5])
		created["many"] = http_metric_histogram (http_cerver, "many_seconds", range (HTTP_METRIC_BUCKETS_MAX + 1))

		static_path = http_cerver_static_path_add (http_cerver, str (public).encode ("utf-8"))
		created["cache"] = http_static_path_set_cache_control (static_path, CACHE_CONTROL.encode ("utf-8"))
		created["long"] = http_static_path_set_cache_control (static_path, b"a" * HTTP_STATIC_PATH_CACHE_CONTROL_SIZE)
		http_static_path_set_precompressed (static_path, True)

		api = http_group (http_cerver, "api")

		@api.get ("/trace")
		@http_json
		def trace (http_receive, request):
			return {"trace": http_request_get_trace_id_string (request)}

		@api.post ("/orders")
		@http_json
		def order_create (http_receive, request):
			http_metric_add (created["orders"], 1)
			http_metric_set (created["queue"], 7)
			http_metric_observe (created["seconds"], 0.3)

			return {"metrics": http_cerver_metrics (http_cerver)}

		@api.get ("/late")
		@http_json
		def late (http_receive, request):
			return {"created": http_metric_counter (http_cerver, "late_total") is not None}

		@api.get ("/broken")
		@http_json
		def broken (http_receive, request):
			try:
				raise RuntimeError ("the report failed")

			except RuntimeError:
				cerver_log_traceback (message="The report could not be made:")

			cerver_log_traceback (ValueError ("another one"))

			return {"logged": True}

		@api.post ("/pieces", body_streaming=True)
		@http_json
		def pieces (http_receive, request):
			length = sum (len (piece) for piece in http_request_body_stream (request))
			cerver_log_traceback (ValueError (http_request_get_trace_id_string (request)))

			return {"length": length}

		return service

	# the log of cerver writes nothing before it
	cerver_init ()

	with HttpTestClient (create_service) as test_client:
		yield test_client

	cerver_end ()

class TestMetrics:
	def test_the_series_are_created_before_the_start (self, client):
		assert all (created[name] for name in ("orders", "queue", "seconds"))

	def test_a_series_that_is_not_valid_is_not_created (self, client):
		assert [created[name] for name in ("again", "reserved", "unordered", "many")] == [None] * 4

	def test_a_series_is_not_created_after_the_start (self, client):
		assert client.get ("/api/late").json () == {"created": False}

	def test_the_values_are_in_the_metrics_of_the_cerver (self, client):
		client.post ("/api/orders")
		metrics = client.post ("/api/orders").json ()["metrics"]

		assert "# HELP orders_total The orders that were created" in metrics
		assert "\norders_total 2\n" in metrics
		assert '\nqueue_size{queue="reports"} 7\n' in metrics
		assert '\nreport_seconds_bucket{le="0.1"} 0\n' in metrics
		assert '\nreport_seconds_bucket{le="0.5"} 2\n' in metrics
		assert '\nreport_seconds_bucket{le="+Inf"} 2\n' in metrics
		assert "\nreport_seconds_count 2\n" in metrics

	def test_a_series_that_does_not_exist_is_ignored (self):
		for change in (http_metric_add, http_metric_set, http_metric_observe):
			change (None, 1)

class TestTrace:
	def test_the_trace_id_of_a_request (self, client):
		assert client.get ("/api/trace", headers={"traceparent": TRACE}).json () == {"trace": TRACE_ID}

	@pytest.mark.parametrize ("headers", [{}, {"traceparent": "not a trace"}, {"traceparent": "00-" + "0" * 32 + "-b7ad6b7169203331-01"}])
	def test_a_request_without_a_valid_trace (self, client, headers):
		assert client.get ("/api/trace", headers=headers).json () == {"trace": None}

@pytest.fixture
def log_json (capfd):
	"""Returns what reads the messages of the log, that is in JSON during the test: the errors go to stderr at once."""
	capfd.readouterr ()
	cerver_log_set_format (LOG_FORMAT_JSON)

	yield lambda: [json.loads (line) for line in capfd.readouterr ().err.splitlines ()]

	cerver_log_set_format (LOG_FORMAT_TEXT)

class TestLog:
	def test_a_traceback_is_one_message_of_the_log (self, client, capfd):
		capfd.readouterr ()
		assert client.get ("/api/broken").json () == {"logged": True}

		text = capfd.readouterr ().err

		# one header for each exception, before all its lines
		assert text.count ("ERROR") == 2
		assert text.index ("The report could not be made:\nTraceback") < text.index ("RuntimeError: the report failed\n")
		assert text.index ("RuntimeError: the report failed\n") < text.index ("An exception was raised:\nValueError: another one\n")

	def test_the_messages_in_json_have_the_request (self, client, log_json):
		response = client.get ("/api/broken", headers={"traceparent": TRACE})
		first, second = log_json ()

		assert response.status == HTTP_STATUS_OK
		assert (first["level"], second["level"]) == ("error", "error")
		assert first["message"].startswith ("The report could not be made:\nTraceback (most recent call last):\n")
		assert first["message"].rstrip ("\n").endswith ("RuntimeError: the report failed")
		assert second["message"].rstrip ("\n") == "An exception was raised:\nValueError: another one"

		request_id = response.headers["X-Request-Id"]
		assert request_id
		assert [(message["request_id"], message["trace_id"]) for message in (first, second)] == [(request_id, TRACE_ID)] * 2

	def test_the_messages_of_the_streams_of_a_connection_have_their_own_request (self, client, log_json):
		traces = [f"{number:032x}" for number in range (1, 9)]

		connection = Http2Client (client.port)
		streams = {
			trace: connection.request ("POST", "/api/pieces", b"x" * 40000, [("traceparent", f"00-{trace}-b7ad6b7169203331-01")])
			for trace in traces
		}
		responses = connection.wait ()
		connection.close ()

		assert [json.loads (responses[stream].body) for stream in streams.values ()] == [{"length": 40000}] * len (traces)

		messages = {message["trace_id"]: message for message in log_json ()}
		assert sorted (messages) == traces

		for trace, stream in streams.items ():
			assert messages[trace]["message"].rstrip ("\n").endswith (f"ValueError: {trace}")
			assert messages[trace]["request_id"] == responses[stream].headers[b"x-request-id"].decode ()

	def test_a_message_out_of_a_request_does_not_have_one (self, client, log_json):
		cerver_log_traceback (ValueError ("alone"))

		message, = log_json ()

		assert (message["level"], message["message"].rstrip ("\n")) == ("error", "An exception was raised:\nValueError: alone")
		assert ("request_id" not in message) and ("trace_id" not in message)

	def test_a_traceback_that_does_not_fit_keeps_its_end (self, client, log_json):
		cerver_log_traceback (ValueError ("x" * LOG_TRACEBACK_SIZE + " the end"))

		message, = log_json ()

		assert message["message"].rstrip ("\n").endswith ("x the end")
		assert "truncated" not in message

	def test_a_long_message_and_a_zero_do_not_take_the_end_of_a_traceback (self, client, log_json):
		cerver_log_traceback (ValueError ("x" * LOG_TRACEBACK_SIZE + " a\0b the end"), "m" * LOG_MESSAGE_SIZE + "\ud800")
		cerver_log_traceback (ValueError ("another"), "\ud800 before")

		first, second = log_json ()

		assert first["message"].startswith ("mmm")
		assert first["message"].rstrip ("\n").endswith ("a b the end")
		assert second["message"].startswith ("\\ud800 before\n")

	def test_the_characters_of_control_do_not_take_the_end_of_a_traceback (self, client, log_json):
		cerver_log_traceback (ValueError ("\x01" * LOG_TRACEBACK_SIZE + " the end"))

		message, = log_json ()

		assert message["message"].rstrip ("\n").endswith (" the end")
		assert "truncated" not in message

	def test_a_character_that_does_not_fit_is_left_out (self, client, log_json):
		cerver_log_traceback (ValueError ("ñ" * LOG_TRACEBACK_SIZE + "xy"), "a" + "ñ" * LOG_MESSAGE_SIZE)

		message, = log_json ()

		assert "\ufffd" not in message["message"]
		assert message["message"].rstrip ("\n").endswith ("ñxy")

	def test_an_exception_that_can_not_be_read_is_still_logged (self, client, log_json):
		class Unreadable (Exception):

			@property
			def __cause__ (self):
				raise RuntimeError ("the cause")

		cerver_log_traceback (Unreadable ("alone"))

		message, = log_json ()

		assert "Unreadable" in message["message"]

	def test_an_exception_whose_type_can_not_be_read_is_still_logged (self, client, log_json):
		class Unreadable (type):

			def __getattribute__ (self, name):
				raise RuntimeError (name)

		class Hidden (Exception, metaclass=Unreadable):
			pass

		cerver_log_traceback (Hidden ("alone"), "The report failed:")

		message, = log_json ()

		assert message["message"].startswith ("The report failed:\n")

	def test_the_bytes_that_are_not_utf_8_are_not_lost (self, client, log_json):
		cerver_log_traceback (ValueError ("alone"), "año".encode ("latin-1"))

		message, = log_json ()

		assert message["message"].startswith ("a\\xf1o\n")

	def test_no_character_of_control_is_written (self, client, log_json):
		cerver_log_traceback (ValueError ("a\x1b[31m\x7f\x9b2Jb"), "one\r\x85two")

		message, = log_json ()

		assert message["message"].startswith ("one  two\n")
		assert message["message"].rstrip ("\n").endswith ("ValueError: a [31m  2Jb")

class TestStatics:
	def test_the_cache_control_was_set_and_the_one_that_does_not_fit_was_not (self, client):
		assert (created["cache"], created["long"]) == (0, 1)

		response = client.get ("/plain.txt")

		assert (response.status, response.body) == (HTTP_STATUS_OK, b"plain\n")
		assert response.headers["Cache-Control"] == CACHE_CONTROL

	def test_the_compressed_copy_is_sent_to_who_takes_gzip (self, client):
		original = client.get ("/app.js")
		compressed = client.get ("/app.js", headers={"Accept-Encoding": "gzip"})

		assert original.headers.get ("Content-Encoding") is None
		assert compressed.headers["Content-Encoding"] == "gzip"
		assert gzip.decompress (compressed.body) == original.body
		assert "Accept-Encoding" in compressed.headers["Vary"]

class TestBroadcast:
	def test_a_web_cerver_that_has_no_packet_is_an_error (self, client):
		sent = c_size_t (99)

		assert cerver_broadcast_to_all_clients (client.cerver, None, byref (sent)) == 1
