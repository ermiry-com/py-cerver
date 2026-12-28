"""Async handlers: a request waits for its coroutine without a thread of the cerver.

Every coroutine of the process runs in one loop of asyncio, in its own thread. A handler that awaits (another service,
a model, a queue) lets the others go on; one that blocks, like time.sleep () or a client that is not async, stops all
of them, and the loop says it in the log after 100 ms.

	python3 examples/coroutines/quick.py
	curl http://localhost:8080/api/items/42
	curl http://localhost:8080/api/plain
	curl http://localhost:8080/api/blocks       # the log warns that the loop was blocked
"""

import asyncio
import os
import sys
import time

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_run
from cerver.http import HTTP_STATUS_NOT_FOUND
from cerver.http import HTTP_STATUS_OK
from cerver.http import HttpError
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_request_get_param_value
from cerver.http import http_response_json_send

SERVICE_NAME = "coroutines"

SERVICE_PORT = int (os.environ.get ("PORT", 8080))

FIND_SECONDS = 0.1
BLOCK_SECONDS = 0.5

MISSING_ITEM = "0"

items = {}

async def item_find (item: str) -> dict:
	"""What another service would answer, after a while."""
	await asyncio.sleep (FIND_SECONDS)

	if (item == MISSING_ITEM):
		raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

	return {"id": item, "name": items.get (item, "unknown")}

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT, handler_type=CERVER_HANDLER_TYPE_EVENTS)

	api = http_group (http_cerver_get (service), "api")

	@api.on_startup
	async def items_load ():
		"""Runs inside of the loop before its first request, like the function that opens an async client."""
		items["42"] = "chair"

	@api.on_shutdown
	async def items_close ():
		"""Runs inside of the loop when the cerver stops, after its last request."""
		items.clear ()

	@api.get ("/items/:id")
	@http_json
	async def item_info (http_receive, request):
		"""GET /api/items/:id, it returns its data like any handler of http_json"""
		return await item_find (http_request_get_param_value (request, "id"))

	@api.get ("/plain")
	async def plain (http_receive, request):
		"""GET /api/plain, an async handler without http_json sends its own response before it returns"""
		await asyncio.sleep (FIND_SECONDS)
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"plain": True})

	@api.get ("/blocks")
	@http_json
	async def blocks (http_receive, request):
		"""GET /api/blocks, what not to do: it does not await, so every other request waits for it"""
		time.sleep (BLOCK_SECONDS)
		return {"blocked": BLOCK_SECONDS}

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
