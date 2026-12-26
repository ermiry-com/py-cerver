"""A service whose process dies in the middle of a handler, started by the tests of the requests that never run twice.

	python3 once.py <port> <redis port> <reserve seconds>

POST /api/die reserves its Idempotency-Key in Redis and ends the process without a response, like a kill.
"""

import os
import sys

import redis

from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_run
from cerver.http import HttpIdempotency
from cerver.http import HttpIdempotencyRedisStore
from cerver.http import HttpJson
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_request_get_custom_header_string

USER_HEADER = "X-User"

DEAD_EXIT_CODE = 7

def main () -> int:
	port, redis_port, reserve_seconds = int (sys.argv[1]), int (sys.argv[2]), float (sys.argv[3])

	store = HttpIdempotencyRedisStore (redis.Redis (host="127.0.0.1", port=redis_port, socket_timeout=1))
	once = HttpIdempotency (
		store, scope=lambda request: http_request_get_custom_header_string (request, USER_HEADER),
		reserve_seconds=reserve_seconds
	)

	cerver_init ()

	service = http_cerver_configuration ("once", port=port)

	@http_group (http_cerver_get (service), "api").post ("/die")
	@HttpJson (once=once)
	def die (http_receive, request):
		os._exit (DEAD_EXIT_CODE)

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
