"""Handlers that return their data: the status, the headers and the errors of a JSON API, and a single place for the
encoder, the log of the errors and what runs after each response.

	python3 examples/responses/results.py
	curl -i http://localhost:8080/api/items
	curl -i http://localhost:8080/api/items/2
	curl -i http://localhost:8080/api/items/9                        # 404
	curl -i http://localhost:8080/api/items -d '{"name": "chair"}'   # 201 with its Location
	curl -i http://localhost:8080/api/broken                         # 500, the traceback is only in the log
"""

import json
import os
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_CREATED, HTTP_STATUS_NOT_FOUND
from cerver.http import HttpError, HttpJson, HttpResult
from cerver.http import http_cerver_configuration, http_cerver_get, http_group
from cerver.http import http_request_get_body_json, http_request_get_named_param_string
from cerver.utils import cerver_log_success

SERVICE_NAME = "results"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

items = {1: "table", 2: "lamp"}

def request_record (request, result, error, seconds) -> None:
	"""Runs after each response, a service can save its stats here."""
	status = result.status if (result is not None) else "sent by its handler"
	cerver_log_success (f"{status} in {seconds * 1000:.2f} ms")

# text with accents is sent as it is
service_json = HttpJson (encode=lambda data: json.dumps (data, ensure_ascii=False), after=request_record)

def item_find (item_id: str) -> dict:
	"""An error can be raised from any depth."""
	name = items.get (int (item_id))
	if (name is None):
		raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

	return {"id": int (item_id), "name": name}

def register (http_cerver: int) -> None:
	api = http_group (http_cerver, "api")

	@api.get ("/items")
	@service_json
	def items_all (http_receive, request):
		return [{"id": item_id, "name": name} for item_id, name in items.items ()]

	@api.get ("/items/:id<int>")
	@service_json
	def item_info (http_receive, request):
		return item_find (http_request_get_named_param_string (request, "id"))

	@api.post ("/items")
	@service_json
	def item_create (http_receive, request):
		body = http_request_get_body_json (request)
		if ((not isinstance (body, dict)) or (not body.get ("name"))):
			raise HttpError (HTTP_STATUS_BAD_REQUEST, {"error": "The name is required!"})

		item_id = len (items) + 1
		items[item_id] = body["name"]

		return HttpResult (item_find (str (item_id)), HTTP_STATUS_CREATED, {"Location": f"/api/items/{item_id}"})

	@api.get ("/broken")
	@service_json
	def broken (http_receive, request):
		return 1 / 0

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
