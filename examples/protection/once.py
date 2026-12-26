"""Requests that never run twice: a phone that sends a request again with the same Idempotency-Key gets the response
of the first one, and no second record is created.

	python3 examples/protection/once.py
	curl -i http://localhost:8080/api/orders -H "X-User: ana" -H "Idempotency-Key: 1" -d '{"product": "chair"}'   # 201
	curl -i http://localhost:8080/api/orders -H "X-User: ana" -H "Idempotency-Key: 1" -d '{"product": "chair"}'   # the same 201
	curl -i http://localhost:8080/api/orders -H "X-User: ana" -H "Idempotency-Key: 1" -d '{"product": "table"}'   # 422
	curl -i http://localhost:8080/api/orders -H "X-User: eva" -H "Idempotency-Key: 1" -d '{"product": "chair"}'   # another order
	curl -i http://localhost:8080/api/orders -H "X-User: ana" -d '{"product": "chair"}'                           # 400

This store is the one of the tests, in the memory of one process. A service keeps its keys in Redis, with commands of
one key and a time for the socket, so a Redis that does not answer is a 503 and not a request that waits:

	store = HttpIdempotencyRedisStore (redis.Redis (host="redis", socket_timeout=1))

It is not "exactly once": if the process dies after it wrote and before it answered, the retry runs again when its
reservation ends. What can not be twice needs a unique index too.
"""

import os
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HttpIdempotency, HttpIdempotencyMemoryStore, HttpJson, HttpResult
from cerver.http import http_cerver_configuration, http_cerver_get, http_group
from cerver.http import http_request_get_body_json, http_request_get_custom_header_string

SERVICE_NAME = "once"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

orders = []

def request_user (request: int) -> str | None:
	"""Who the request is of: it goes inside each key, so a client never gets the response of another.

	A real service returns the id of the user of its token; a request for which this returns None is rejected.
	"""
	return http_request_get_custom_header_string (request, "X-User")

once = HttpIdempotency (HttpIdempotencyMemoryStore (), scope=request_user, ttl=86400)

# the protection is part of how the handlers are answered: it keeps the bytes of the response right before they are sent
orders_json = HttpJson (once=once)

def register (http_cerver: int) -> None:
	api = http_group (http_cerver, "api")

	@api.post ("/orders")
	@orders_json
	def order_create (http_receive, request):
		body = http_request_get_body_json (request) or {}

		orders.append (body.get ("product"))

		return HttpResult ({"id": len (orders), "product": orders[-1]}, HTTP_STATUS_CREATED)

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
