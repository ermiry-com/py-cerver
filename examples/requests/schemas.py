"""Schemas of the data of a route: the body and the query are declared once, and from there come the validation, the
errors and the OpenAPI document of the service.

	python3 examples/requests/schemas.py
	curl -i http://localhost:8080/api/items -d '{"name": "chair", "price": 120.5, "tags": ["wood"]}'   # 201
	curl -i http://localhost:8080/api/items -d '{"name": "", "price": "120"}'                           # 400, both errors
	curl -i "http://localhost:8080/api/items?limit=1&tags=wood"
	curl -i "http://localhost:8080/api/items?limit=0"                                                   # 400
	curl -i -X PATCH http://localhost:8080/api/items/1 -d '{"notes": null}'                             # removes its notes
	curl -s http://localhost:8080/api/openapi.json
"""

import os
import sys

from typing import Literal

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_STATUS_CREATED, HTTP_STATUS_NOT_FOUND
from cerver.http import HttpError, HttpResult, HttpSchema, field
from cerver.http import http_body, http_json, http_openapi, http_query, http_response
from cerver.http import http_cerver_configuration, http_cerver_get, http_group
from cerver.http import http_request_get_named_param_string

SERVICE_NAME = "schemas"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

class ItemInput (HttpSchema):
	"""What a client sends to create an item."""
	name: str = field (min_len=1, max_len=120, description="How the item is called.")
	price: float = field (minimum=0)
	kind: Literal ["furniture", "tool"] = "furniture"
	tags: list [str] = field (default=list, max_items=20, items=field (min_len=1, max_len=40))
	notes: str | None = None

class ItemChanges (HttpSchema):
	"""The fields of an item that change: one that is missing stays as it is, a null removes the notes."""
	name: str | None = field (default=None, min_len=1, max_len=120)
	price: float | None = field (default=None, minimum=0)
	notes: str | None = None

class Item (ItemInput):
	"""An item of the service."""
	id: int

class ItemsQuery (HttpSchema):
	limit: int = field (default=20, minimum=1, maximum=100)
	tags: list [str] = field (
		default=list, max_items=20, items=field (min_len=1, max_len=40),
		description="Only the items with one of these tags."
	)

items = {}

def item_find (request: int) -> Item:
	item = items.get (int (http_request_get_named_param_string (request, "id")))
	if (item is None):
		raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

	return item

def register (http_cerver: int) -> None:
	api = http_group (http_cerver, "api/items")

	@api.post ("/")
	@http_json
	@http_body (ItemInput)
	@http_response (Item, status=HTTP_STATUS_CREATED)
	def item_create (http_receive, request, body: ItemInput):
		"""Creates an item."""
		item = Item (id=len (items) + 1, **{name: getattr (body, name) for name in body.http_fields})
		items[item.id] = item

		return HttpResult (item, HTTP_STATUS_CREATED, {"Location": f"/api/items/{item.id}"})

	@api.get ("/")
	@http_json
	@http_query (ItemsQuery)
	def items_all (http_receive, request, query: ItemsQuery):
		"""Returns the items, the newest ones first."""
		found = [item for item in items.values () if ((not query.tags) or (set (query.tags) & set (item.tags)))]

		return found[::-1][:query.limit]

	@api.get ("/:id<int>")
	@http_json
	@http_response (Item)
	@http_response (None, status=HTTP_STATUS_NOT_FOUND)
	def item_info (http_receive, request):
		"""Returns an item."""
		return item_find (request)

	@api.patch ("/:id<int>")
	@http_json
	@http_body (ItemChanges, strict=True)
	@http_response (Item)
	def item_update (http_receive, request, body: ItemChanges):
		"""Changes the fields of an item that the body has."""
		item = item_find (request)

		for name in ("name", "price"):
			if (getattr (body, name) is not None):
				setattr (item, name, getattr (body, name))

		# a null is not a missing field
		if (body.given ("notes")):
			item.notes = body.notes

		return item

	# it shows every route: protect it, or add it only outside of production
	http_openapi (http_cerver, "api/openapi.json", title="Items", version="1.0")

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
