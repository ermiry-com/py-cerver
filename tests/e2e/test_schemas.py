"""The schemas of a route in a real cerver: the body and the query that arrive, their errors, and the document."""

import pytest
from datetime import date
from typing import Literal

from openapi_spec_validator import validate

from cerver import cerver_releases
from cerver import cerver_teardown
from cerver.callbacks import callback_wrap
from cerver.http import HTTP_ROUTE_AUTH_TYPE_CUSTOM
from cerver.http import HTTP_STATUS_BAD_REQUEST
from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HTTP_STATUS_NOT_FOUND
from cerver.http import HTTP_STATUS_OK
from cerver.http import HTTP_STATUS_UNAUTHORIZED
from cerver.http import HttpAuthenticationHandler
from cerver.http import HttpOpenApi
from cerver.http import HttpResult
from cerver.http import HttpSchema
from cerver.http import field
from cerver.http import http_body
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_group_set_auth
from cerver.http import http_group_set_authentication_handler
from cerver.http import http_groups
from cerver.http import http_json
from cerver.http import http_openapi
from cerver.http import http_openapi_schema
from cerver.http import http_query
from cerver.http import http_request_get_custom_header_string
from cerver.http import http_request_get_param_value
from cerver.http import http_response
from cerver.http import http_response_json_send
from cerver.testing import HttpTestClient

pytestmark = [pytest.mark.e2e]

BODY_ERROR = {"errors": {"body": "The body must be a JSON object."}}

OBJECT_ID = "6564b0c1e5a5b0f0a1b2c3d4"

class Size (HttpSchema):
	"""The size of an item."""
	width: int = field (minimum=1, description="In centimeters.")
	height: int = 1

class ItemInput (HttpSchema):
	name: str = field (min_len=1, max_len=8)
	price: float = field (minimum=0)
	code: str | None = field (default=None, pattern="[0-9a-f]{4}")
	kind: Literal ["box", "bag"] = "box"
	tags: list [str] = field (default=list, max_items=3)
	size: Size | None = None
	day: date | None = None

class Item (ItemInput):
	id: str

class ItemsQuery (HttpSchema):
	limit: int = field (default=20, minimum=1, maximum=100)
	tags: list [str] = field (default=list)
	all: bool = False

class Tree (HttpSchema):
	value: int
	child: "Tree | None" = None

calls = []

def create_service (port: int) -> int:
	service = http_cerver_configuration ("schemas", port=port, n_threads=4)
	http_cerver = http_cerver_get (service)

	api = http_group (http_cerver, "api")
	items = api.subgroup ("items")

	@items.post ("/")
	@http_json
	@http_body (ItemInput)
	@http_response (Item, status=HTTP_STATUS_CREATED)
	def item_create (http_receive, request, body: ItemInput):
		"""Creates an item.

		Its id is always the same one.
		"""
		calls.append (body)
		return HttpResult (Item (id=OBJECT_ID, **{name: getattr (body, name) for name in body.http_fields}), HTTP_STATUS_CREATED)

	@items.get ("/")
	@http_json
	@http_query (ItemsQuery)
	@http_response (Item)
	def items_all (http_receive, request, query: ItemsQuery):
		return {"limit": query.limit, "tags": query.tags, "all": query.all, "given": query.given ("limit")}

	@items.get ("/:id<objectid>")
	@http_json
	@http_response (Item)
	@http_response (None, status=HTTP_STATUS_NOT_FOUND)
	def item_info (http_receive, request):
		return [Item (id=OBJECT_ID, name="one", price=1.5, size=Size (width=2), day=date (2026, 12, 25))]

	@items.patch ("/:id<objectid>")
	@http_json
	@http_body (ItemInput, strict=True)
	@http_query (ItemsQuery)
	def item_update (http_receive, request, body: ItemInput, query: ItemsQuery):
		return {"given": sorted (body.http_given), "limit": query.limit}

	@items.put ("/trees/:number<int>/*rest")
	@http_json
	@http_body (Tree)
	def tree_set (http_receive, request, body: Tree):
		return body

	@api.get ("/plain")
	def plain (http_receive, request):
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"plain": True})

	api.root (1, http_json (lambda http_receive, request: {"root": True}))

	http_openapi (http_cerver, "api/openapi.json", title="Items", version="1.0", description="The items.")

	return service

@pytest.fixture (scope="module")
def client ():
	with HttpTestClient (create_service) as test_client:
		yield test_client

@pytest.fixture (autouse=True)
def records ():
	calls.clear ()

class TestBody:
	def test_a_valid_body_reaches_the_handler_as_its_schema (self, client):
		response = client.post ("/api/items", json={"name": "one", "price": 2, "size": {"width": 3}, "day": "2026-12-25"})

		assert response.status == HTTP_STATUS_CREATED
		assert response.json () == {
			"name": "one", "price": 2.0, "code": None, "kind": "box", "tags": [],
			"size": {"width": 3, "height": 1}, "day": "2026-12-25", "id": OBJECT_ID
		}

		assert isinstance (calls[0], ItemInput)
		assert calls[0].size.width == 3

	def test_all_the_errors_are_answered_together_and_the_handler_does_not_run (self, client):
		response = client.post ("/api/items", json={"price": "2", "code": "xyz", "kind": "can", "size": {"width": 0}})

		assert response.status == HTTP_STATUS_BAD_REQUEST
		assert response.json () == {"errors": {
			"name": "Field name is required.",
			"price": "Field price is invalid.",
			"code": "Field code is invalid.",
			"kind": "Field kind must be one of box, bag.",
			"size.width": "Field size.width must be between 1 and None."
		}}
		assert calls == []

	@pytest.mark.parametrize ("body", [
		None, "", "{", "[]", "5", "null", '{"name": "a", "price": NaN}', '{"name": "a", "price": 1e400}',
		b'{"name": "\xff", "price": 1}', "[" * 100000
	])
	def test_a_body_that_is_not_a_json_object (self, client, body):
		response = client.post ("/api/items", body=body, headers={"Content-Type": "application/json"})

		assert response.status == HTTP_STATUS_BAD_REQUEST
		assert response.json () == BODY_ERROR
		assert calls == []

	def test_a_field_that_is_not_of_the_schema_is_ignored (self, client):
		assert client.post ("/api/items", json={"name": "a", "price": 1, "other": 1}).status == HTTP_STATUS_CREATED

	def test_strict_rejects_it_and_the_errors_of_the_query_come_with_the_ones_of_the_body (self, client):
		response = client.patch (f"/api/items/{OBJECT_ID}?limit=0", json={"name": "a", "price": 1, "other": 1})

		assert response.status == HTTP_STATUS_BAD_REQUEST
		assert response.json () == {"errors": {
			"limit": "Field limit must be between 1 and 100.", "other": "Field other is unknown."
		}}

	def test_a_null_is_given_and_a_missing_field_is_not (self, client):
		response = client.patch (f"/api/items/{OBJECT_ID}", json={"name": "a", "price": 1, "size": None})

		assert response.json () == {"given": ["name", "price", "size"], "limit": 20}

	def test_a_schema_that_a_handler_returns_is_its_json (self, client):
		response = client.put ("/api/items/trees/5/a/b", json={"value": 1, "child": {"value": 2}})

		assert response.json () == {"value": 1, "child": {"value": 2, "child": None}}

		assert client.get (f"/api/items/{OBJECT_ID}").json ()[0]["size"] == {"width": 2, "height": 1}

class TestQuery:
	def test_the_values_are_converted (self, client):
		response = client.get ("/api/items?limit=5&tags=a,b&all=true")

		assert response.json () == {"limit": 5, "tags": ["a", "b"], "all": True, "given": True}

	def test_the_defaults (self, client):
		for path in ("/api/items", "/api/items?limit=&other=1"):
			assert client.get (path).json () == {"limit": 20, "tags": [], "all": False, "given": False}

	def test_the_errors (self, client):
		response = client.get ("/api/items?limit=five&all=maybe")

		assert response.status == HTTP_STATUS_BAD_REQUEST
		assert response.json () == {"errors": {"limit": "Field limit is invalid.", "all": "Field all is invalid."}}

class TestDocument:
	@pytest.fixture (scope="class")
	def document (self, client):
		response = client.get ("/api/openapi.json")

		assert response.status == HTTP_STATUS_OK
		assert response.headers["Content-Type"] == "application/json"

		return response.json ()

	def test_it_is_a_valid_openapi_document (self, document):
		validate (document)

		assert document["openapi"] == "3.1.0"
		assert document["info"] == {"title": "Items", "version": "1.0", "description": "The items."}

	def test_it_has_every_route_of_the_groups_and_not_its_own (self, document):
		assert {path: sorted (methods) for path, methods in document["paths"].items ()} == {
			"/api": ["get"],
			"/api/plain": ["get"],
			"/api/items": ["get", "post"],
			"/api/items/{id}": ["get", "patch"],
			"/api/items/trees/{number}/{rest}": ["put"]
		}

	def test_a_route_without_schemas_has_its_method_and_its_path (self, document):
		assert document["paths"]["/api/plain"]["get"] == {
			"operationId": "plain", "responses": {"200": {"description": "The response with the status 200."}}
		}

	def test_the_params_come_from_the_path (self, document):
		assert document["paths"]["/api/items/{id}"]["get"]["parameters"] == [
			{"name": "id", "in": "path", "required": True, "schema": {"type": "string", "pattern": "^[0-9a-fA-F]{24}$"}}
		]

		parameters = document["paths"]["/api/items/trees/{number}/{rest}"]["put"]["parameters"]
		assert [(parameter["name"], parameter["schema"]) for parameter in parameters] == [
			("number", {"type": "integer"}), ("rest", {"type": "string"})
		]

	def test_the_body_and_the_responses (self, document):
		operation = document["paths"]["/api/items"]["post"]

		assert operation["operationId"] == "item_create"
		assert operation["summary"] == "Creates an item."
		assert operation["description"] == "Creates an item.\n\nIts id is always the same one."
		assert operation["requestBody"] == {
			"required": True, "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ItemInput"}}}
		}
		assert operation["responses"]["201"]["content"] == {
			"application/json": {"schema": {"$ref": "#/components/schemas/Item"}}
		}
		assert "errors" in operation["responses"]["400"]["content"]["application/json"]["schema"]["properties"]

		assert document["paths"]["/api/items/{id}"]["get"]["responses"]["404"] == {
			"description": "The response with the status 404."
		}

	def test_the_query (self, document):
		parameters = document["paths"]["/api/items"]["get"]["parameters"]

		assert parameters == [
			{
				"name": "limit", "in": "query", "required": False,
				"schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}
			},
			{
				"name": "tags", "in": "query", "required": False,
				"schema": {"type": "array", "items": {"type": "string"}, "default": []},
				"style": "form", "explode": False
			},
			{"name": "all", "in": "query", "required": False, "schema": {"type": "boolean", "default": False}}
		]

	def test_the_schemas (self, document):
		schemas = document["components"]["schemas"]

		assert sorted (schemas) == ["Item", "ItemInput", "ItemInputStrict", "Size", "SizeStrict", "Tree"]

		assert schemas["ItemInput"] == {
			"type": "object",
			"properties": {
				"name": {"type": "string", "minLength": 1, "maxLength": 8},
				"price": {"type": "number", "minimum": 0},
				"code": {"anyOf": [{"type": "string", "pattern": "^(?:[0-9a-f]{4})$"}, {"type": "null"}], "default": None},
				"kind": {"enum": ["box", "bag"], "default": "box"},
				"tags": {"type": "array", "items": {"type": "string"}, "maxItems": 3, "default": []},
				"size": {"anyOf": [{"$ref": "#/components/schemas/Size"}, {"type": "null"}], "default": None},
				"day": {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}], "default": None}
			},
			"required": ["name", "price"]
		}

		assert schemas["Size"]["description"] == "The size of an item."
		assert schemas["Size"]["properties"]["width"] == {"type": "integer", "minimum": 1, "description": "In centimeters."}
		assert schemas["Item"]["required"] == ["name", "price", "id"]
		assert schemas["Tree"]["properties"]["child"]["anyOf"][0] == {"$ref": "#/components/schemas/Tree"}

	def test_a_strict_body_says_that_it_rejects_other_fields (self, document):
		operation = document["paths"]["/api/items/{id}"]["patch"]

		assert operation["requestBody"]["content"]["application/json"]["schema"] == {
			"$ref": "#/components/schemas/ItemInputStrict"
		}

		schemas = document["components"]["schemas"]
		assert schemas["ItemInputStrict"]["additionalProperties"] is False
		assert schemas["ItemInputStrict"]["properties"]["size"]["anyOf"][0] == {"$ref": "#/components/schemas/SizeStrict"}
		assert schemas["SizeStrict"]["additionalProperties"] is False
		assert "additionalProperties" not in schemas["ItemInput"]

	def test_the_document_is_made_once (self, client, document):
		assert client.get ("/api/openapi.json").json () == document

class TestGroup:
	def test_the_document_has_the_authentication_of_its_group (self):
		def authenticate (http_receive, request) -> int:
			return int (http_request_get_custom_header_string (request, "X-Api-Key") != "key")

		def create_group (port: int) -> int:
			service = http_cerver_configuration ("group", port=port)
			http_cerver = http_cerver_get (service)

			api = http_group (http_cerver, "api")
			http_group_set_auth (api.group, HTTP_ROUTE_AUTH_TYPE_CUSTOM)
			http_group_set_authentication_handler (api.group, callback_wrap (authenticate, HttpAuthenticationHandler))

			document = HttpOpenApi (http_cerver, "Items", "1.0")

			@api.get ("openapi.json")
			@document.json
			def openapi_handler (http_receive, request):
				return None

			return service

		with HttpTestClient (create_group) as test_client:
			assert test_client.get ("/api/openapi.json").status == HTTP_STATUS_UNAUTHORIZED

			response = test_client.get ("/api/openapi.json", headers={"X-Api-Key": "key"})

			assert (response.status, response.headers["Content-Type"]) == (HTTP_STATUS_OK, "application/json")
			assert response.json ()["info"] == {"title": "Items", "version": "1.0"}
			assert list (response.json ()["paths"]) == ["/api/openapi.json"]
			validate (response.json ())

class TestRelease:
	def test_the_groups_of_a_cerver_are_forgotten_when_it_is_released (self):
		documents = []

		# without a client of tests: a cerver that is released and another one, that can get its address
		for name in ("first", "second"):
			service = http_cerver_configuration (name, port=0)
			http_cerver = http_cerver_get (service)

			http_group (http_cerver, name).get ("/") (http_json (lambda http_receive, request: None))

			assert [group.prefix for group in http_groups[http_cerver]] == [name]
			documents.append (HttpOpenApi (http_cerver, name, "1.0").document ())

			assert cerver_teardown (service) == 0
			assert http_cerver not in http_groups

		assert [list (document["paths"]) for document in documents] == [["/first"], ["/second"]]

	def test_a_release_that_fails_does_not_keep_the_cerver (self):
		def fail (cerver):
			raise RuntimeError ("the release failed")

		service = http_cerver_configuration ("failed", port=0)
		http_cerver = http_cerver_get (service)
		http_group (http_cerver, "failed")

		cerver_releases.insert (0, fail)

		try:
			assert cerver_teardown (service) == 0

		finally:
			cerver_releases.remove (fail)

		assert http_cerver not in http_groups

class TestSchemaAlone:
	def test_the_json_schema_of_a_schema (self):
		schema = http_openapi_schema (ItemInput, strict=True)

		assert schema["additionalProperties"] is False
		assert schema["properties"]["size"]["anyOf"][0] == {"$ref": "#/$defs/SizeStrict"}
		assert schema["$defs"]["SizeStrict"]["additionalProperties"] is False
		assert "additionalProperties" not in http_openapi_schema (ItemInput)

	def test_a_schema_that_has_itself_inside (self):
		schema = http_openapi_schema (Tree)

		assert schema["properties"]["child"]["anyOf"][0] == {"$ref": "#/$defs/Tree"}
		assert schema["$defs"]["Tree"]["properties"] == schema["properties"]
