"""An API of items: groups, params, authentication and errors.

	python examples/items.py
	curl -H 'Authorization: Bearer demo' -d '{"name": "first"}' localhost:8080/api/items
	curl -H 'Authorization: Bearer demo' localhost:8080/api/items/1
"""

import os
from itertools import count
from threading import Lock

from cerver.http import HttpApp
from cerver.http import HttpContext
from cerver.http import HttpError

TOKENS = {"Bearer demo": {"name": "demo"}}

app = HttpApp (port=int (os.environ.get ("PORT", "8080")), threads=8, health="/health", ready="/ready")

lock = Lock ()
numbers = count (1)
values: dict = {}

def authenticate (context: HttpContext) -> dict | None:
	"""Returns the user of a token, None answers with 401."""
	return TOKENS.get (context.header ("Authorization"))

items = app.group ("/api/items", auth=authenticate)

@items.get ()
def items_list (context: HttpContext) -> dict:
	"""GET /api/items"""
	with lock:
		return {"items": list (values.values ())}

@items.post ()
def items_create (context: HttpContext) -> dict:
	"""POST /api/items"""
	try:
		name = context.json ()["name"]

	except (KeyError, TypeError, ValueError) as error:
		raise HttpError (400, "An item needs a name!") from error

	if ((not isinstance (name, str)) or (not name)):
		raise HttpError (400, "The name of an item is a text!")

	with lock:
		item = {"id": next (numbers), "name": name, "user": context.user["name"]}
		values[item["id"]] = item

	context.status = 201

	return item

@items.get ("/:id<int>")
def items_get (context: HttpContext) -> dict:
	"""GET /api/items/:id"""
	with lock:
		item = values.get (int (context.params["id"]))

	if (item is None):
		raise HttpError (404, "Item not found!")

	return item

if (__name__ == "__main__"):
	app.run ()
