"""The live events: a handler opens a stream, and any thread publishes to the clients of a channel."""

import pytest
import socket
import time

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import CERVER_HANDLER_TYPE_THREADS
from cerver.http import HTTP_EVENT_PUBLISH_INVALID
from cerver.http import HTTP_EVENT_PUBLISH_TAKEN
from cerver.http import HTTP_EVENT_PUBLISH_TOO_LARGE
from cerver.http import HTTP_EVENT_SEND_TAKEN
from cerver.http import HTTP_EVENTS_DEFAULT_MAX_QUEUE
from cerver.http import HTTP_STATUS_SERVICE_UNAVAILABLE
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_events_close
from cerver.http import http_cerver_events_count
from cerver.http import http_cerver_events_publish
from cerver.http import http_cerver_get
from cerver.http import http_event_stream_get_last_id
from cerver.http import http_event_stream_join
from cerver.http import http_event_stream_open
from cerver.http import http_event_stream_ready
from cerver.http import http_event_stream_send
from cerver.http import http_group
from cerver.http import http_response_json_send
from cerver.testing import HttpTestClient

pytestmark = [pytest.mark.e2e]

CHANNEL = "organization:42"
OTHER_CHANNEL = "organization:43"

WAIT_SECONDS = 4
CLIENTS = 100

last_ids = []

# what the calls of each handler returned: an assert inside of a callback does not fail its test
results = []

def alerts (http_receive, request):
	stream = http_event_stream_open (http_receive)
	if (not stream):
		http_response_json_send (http_receive, HTTP_STATUS_SERVICE_UNAVAILABLE, {"error": "No events!"})
		return

	last_ids.append (http_event_stream_get_last_id (stream))

	joined = http_event_stream_join (stream, CHANNEL.encode ("utf-8"))
	sent = http_event_stream_send (stream, {"missed": True}, name="report", id="7")
	results.append ((joined, sent, http_event_stream_ready (stream)))

def create_service (handler_type: int, port: int) -> int:
	service = http_cerver_configuration ("events", port=port, n_threads=4, handler_type=handler_type)

	http_group (http_cerver_get (service), "api").get ("/alerts") (alerts)

	return service

@pytest.fixture (scope="module")
def client ():
	with HttpTestClient (lambda port: create_service (CERVER_HANDLER_TYPE_EVENTS, port)) as test_client:
		test_client.http_cerver = http_cerver_get (test_client.cerver)
		yield test_client

@pytest.fixture (autouse=True)
def records ():
	last_ids.clear ()
	results.clear ()

def listen (client, headers: str = "") -> socket.socket:
	connection = socket.create_connection (("127.0.0.1", client.port), timeout=WAIT_SECONDS)
	connection.sendall (f"GET /api/alerts HTTP/1.1\r\nHost: localhost\r\n{headers}\r\n".encode ("utf-8"))
	return connection

def read_until (connection: socket.socket, text: bytes) -> bytes:
	received = b""
	while (text not in received):
		piece = connection.recv (1 << 16)
		if (not piece):
			break

		received += piece

	return received

def count_wait (client, channel: str, count: int) -> None:
	limit = time.monotonic () + WAIT_SECONDS
	while ((http_cerver_events_count (client.http_cerver, channel.encode ("utf-8")) != count) and (time.monotonic () < limit)):
		time.sleep (0.01)

	assert http_cerver_events_count (client.http_cerver, channel.encode ("utf-8")) == count

def ready_wait (count: int) -> None:
	"""Waits for the handlers, a channel that closes before them refuses their calls."""
	limit = time.monotonic () + WAIT_SECONDS
	while ((len (results) < count) and (time.monotonic () < limit)):
		time.sleep (0.01)

	assert results == [(0, HTTP_EVENT_SEND_TAKEN, 0)] * count

class TestEvents:

	def test_a_stream_gets_what_it_missed_and_what_is_published (self, client):
		with listen (client) as connection:
			head = read_until (connection, b"data: {\"missed\": true}\n\n")

			assert b"200" in head.split (b"\r\n")[0]
			assert b"text/event-stream" in head.lower ()
			assert b"event: report\n" in head
			assert b"id: 7\n" in head

			count_wait (client, CHANNEL, 1)
			ready_wait (1)

			result, streams = http_cerver_events_publish (client.http_cerver, CHANNEL, {"status": "ready"}, name="report", id="8")

			assert (result, streams) == (HTTP_EVENT_PUBLISH_TAKEN, 1)
			assert b"id: 8\n" in read_until (connection, b"data: {\"status\": \"ready\"}\n\n")

			assert http_cerver_events_close (client.http_cerver, CHANNEL.encode ("utf-8")) == 1

		count_wait (client, CHANNEL, 0)

	def test_the_last_id_of_a_client_that_connects_again (self, client):
		with listen (client, "Last-Event-ID: 1081\r\n") as connection:
			read_until (connection, b"\n\n")
			count_wait (client, CHANNEL, 1)
			ready_wait (1)

			assert last_ids == [b"1081"]

			http_cerver_events_close (client.http_cerver, CHANNEL.encode ("utf-8"))

		count_wait (client, CHANNEL, 0)

	def test_one_call_publishes_to_every_client_of_a_channel (self, client):
		connections = [listen (client) for _ in range (CLIENTS)]

		try:
			count_wait (client, CHANNEL, CLIENTS)
			ready_wait (CLIENTS)

			assert http_cerver_events_publish (client.http_cerver, OTHER_CHANNEL, "nobody") == (HTTP_EVENT_PUBLISH_TAKEN, 0)
			assert http_cerver_events_publish (client.http_cerver, CHANNEL, "many\nlines") == (HTTP_EVENT_PUBLISH_TAKEN, CLIENTS)

			for connection in connections:
				assert b"data: many\ndata: lines\n\n" in read_until (connection, b"data: lines\n\n")

		finally:
			http_cerver_events_close (client.http_cerver, CHANNEL.encode ("utf-8"))

			for connection in connections:
				connection.close ()

		count_wait (client, CHANNEL, 0)

	def test_an_event_that_can_not_be_sent_is_refused (self, client):
		assert http_cerver_events_publish (client.http_cerver, CHANNEL, "x", name="a\nb")[0] == HTTP_EVENT_PUBLISH_INVALID
		assert http_cerver_events_publish (client.http_cerver, CHANNEL, "x", id="a\rb")[0] == HTTP_EVENT_PUBLISH_INVALID
		assert http_cerver_events_publish (
			client.http_cerver, CHANNEL, "x" * (HTTP_EVENTS_DEFAULT_MAX_QUEUE * 2)
		)[0] == HTTP_EVENT_PUBLISH_TOO_LARGE

def test_without_event_loops_the_handler_answers ():
	with HttpTestClient (lambda port: create_service (CERVER_HANDLER_TYPE_THREADS, port)) as client:
		response = client.get ("/api/alerts")

		assert response.status == 503
		assert response.json () == {"error": "No events!"}
