"""Live events and works after the response: the page hears of a new order when it is created.

GET /api/orders/events answers with a stream of Server-Sent Events, that a browser reads with EventSource. POST
/api/orders creates an order, answers at once, and publishes it after its response with http_after (): its client
does not wait for the ones that listen.

	python3 examples/coroutines/events.py
	curl -N http://localhost:8080/api/orders/events                        # in another terminal, it stays open
	curl -X POST http://localhost:8080/api/orders -d '{"product": "chair"}'
	curl -N http://localhost:8080/api/orders/events -H "Last-Event-ID: 1"  # what it missed, then the live ones

The channel is what separates the clients: here it is fixed, and a service makes it from the organization of the
session, never from a value of the request.
"""

import os
import sys
import threading

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_run
from cerver.http import HTTP_EVENT_SEND_TAKEN
from cerver.http import HTTP_STATUS_BAD_REQUEST
from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HTTP_STATUS_SERVICE_UNAVAILABLE
from cerver.http import HttpError
from cerver.http import HttpResult
from cerver.http import http_after
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_events_count
from cerver.http import http_cerver_events_publish
from cerver.http import http_cerver_get
from cerver.http import http_event_stream_get_last_id
from cerver.http import http_event_stream_join
from cerver.http import http_event_stream_open
from cerver.http import http_event_stream_ready
from cerver.http import http_event_stream_send
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_request_get_body_json
from cerver.http import http_response_json_send

SERVICE_NAME = "orders"

SERVICE_PORT = int (os.environ.get ("PORT", 8080))

CHANNEL = b"orders"
EVENT_NAME = "order"

# the most orders that a client that connects again gets, a page that missed more loads them again
MISSED_LIMIT = 32

orders = []
orders_lock = threading.Lock ()

def order_publish (http_cerver: int, order: dict) -> None:
	"""Runs after the response of the request that created the order, in a thread of cerver."""
	http_cerver_events_publish (http_cerver, CHANNEL, order, name=EVENT_NAME, id=str (order["id"]))

def orders_after (last_id: bytes | None) -> list:
	"""Returns the orders that a client missed."""
	last = int (last_id) if (last_id and last_id.isdigit ()) else len (orders)

	with orders_lock:
		return orders[last:][:MISSED_LIMIT]

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT, handler_type=CERVER_HANDLER_TYPE_EVENTS)
	http_cerver = http_cerver_get (service)

	api = http_group (http_cerver, "api/orders")

	@api.get ("/events")
	def orders_events (http_receive, request):
		"""GET /api/orders/events, the stream goes on after this handler returns"""
		stream = http_event_stream_open (http_receive)
		if (not stream):
			# nothing was sent: over the limit of streams, or the cerver stops
			http_response_json_send (http_receive, HTTP_STATUS_SERVICE_UNAVAILABLE, {"error": "No events!"})
			return

		# first the channel, so the live ones wait; then what it missed; then ready, and nothing is lost between them
		http_event_stream_join (stream, CHANNEL)

		for order in orders_after (http_event_stream_get_last_id (stream)):
			if (http_event_stream_send (stream, order, name=EVENT_NAME, id=str (order["id"])) != HTTP_EVENT_SEND_TAKEN):
				break

		http_event_stream_ready (stream)

	@api.post ("/")
	@http_json
	def order_create (http_receive, request):
		"""POST /api/orders, its client gets its answer before anybody is told"""
		body = http_request_get_body_json (request)
		if (not isinstance (body, dict) or ("product" not in body)):
			raise HttpError (HTTP_STATUS_BAD_REQUEST, {"error": "The product is required!"})

		with orders_lock:
			order = {"id": len (orders) + 1, "product": body["product"]}
			orders.append (order)

		# after it was saved, and in the order of the ids
		http_after (http_receive, order_publish, http_cerver, order)

		return HttpResult (order, HTTP_STATUS_CREATED)

	@api.get ("/")
	@http_json
	def orders_status (http_receive, request):
		"""GET /api/orders"""
		return {"orders": len (orders), "listening": http_cerver_events_count (http_cerver, CHANNEL)}

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
