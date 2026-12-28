"""The OpenAPI 3.1 document of a service, made from the routes that its groups remember and from their schemas.

It is off until http_openapi () is called, and it shows every route of the groups of the cerver: protect its route, or
add it only in the tests.
"""

import inspect
import json
import threading

from typing import Any

from ..callbacks import callback_wrap
from ..lib import lib_c_string

from .cerver.routes import http_cerver_route_register
from .decorators import HttpGroup, HttpGroupRoute, http_groups
from .requests.methods import REQUEST_METHOD_GET, REQUEST_METHOD_HEAD, REQUEST_METHOD_POST
from .requests.methods import REQUEST_METHOD_PUT, REQUEST_METHOD_PATCH, REQUEST_METHOD_DELETE
from .requests.methods import REQUEST_METHOD_OPTIONS
from .results import HttpJson
from .routes import HttpHandler, http_route_create
from .schemas import HTTP_SCHEMA_STRING, HTTP_SCHEMA_INTEGER, HTTP_SCHEMA_NUMBER, HTTP_SCHEMA_BOOLEAN
from .schemas import HTTP_SCHEMA_DATETIME, HTTP_SCHEMA_DATE, HTTP_SCHEMA_ARRAY, HTTP_SCHEMA_CHOICE
from .schemas import HTTP_SCHEMA_OBJECT, HttpSchemaField, HttpSchemaType, http_schema_dump
from .status import HTTP_STATUS_OK, HTTP_STATUS_BAD_REQUEST
from .validator import HTTP_PARAM_VALIDATOR_OBJECTID, HTTP_PARAM_VALIDATOR_INT, HTTP_PARAM_VALIDATOR_UUID

__all__ = [
	"HTTP_OPENAPI_VERSION", "HTTP_OPENAPI_METHODS", "HTTP_OPENAPI_PARAMS",
	"HttpOpenApiNames", "HttpOpenApi",
	"http_openapi", "http_openapi_path", "http_openapi_type", "http_openapi_schema"
]

HTTP_OPENAPI_VERSION = "3.1.0"

# the methods that a document describes, by their REQUEST_METHOD_* value
HTTP_OPENAPI_METHODS = {
	REQUEST_METHOD_GET: "get",
	REQUEST_METHOD_HEAD: "head",
	REQUEST_METHOD_POST: "post",
	REQUEST_METHOD_PUT: "put",
	REQUEST_METHOD_PATCH: "patch",
	REQUEST_METHOD_DELETE: "delete",
	REQUEST_METHOD_OPTIONS: "options"
}

# the schema of a param of a path by its validator, like the one of ":id<objectid>"
HTTP_OPENAPI_PARAMS = {
	HTTP_PARAM_VALIDATOR_OBJECTID: {"type": "string", "pattern": "^[0-9a-fA-F]{24}$"},
	HTTP_PARAM_VALIDATOR_INT: {"type": "integer"},
	HTTP_PARAM_VALIDATOR_UUID: {"type": "string", "format": "uuid"}
}

HTTP_OPENAPI_PARAM = {"type": "string"}

# what the errors of a body or of a query are answered with
HTTP_OPENAPI_ERRORS = {
	"type": "object",
	"properties": {"errors": {"type": "object", "additionalProperties": {"type": "string"}}},
	"required": ["errors"]
}

HTTP_OPENAPI_ERRORS_DESCRIPTION = "The errors of the data of the request, by the name of their field."
HTTP_OPENAPI_RESPONSE_DESCRIPTION = "The response with the status {status}."

HTTP_OPENAPI_REFERENCE = "#/components/schemas/"

# where the schemas inside another are when it is described alone
HTTP_OPENAPI_DEFINITIONS = "$defs"
HTTP_OPENAPI_DEFINITIONS_REFERENCE = "#/$defs/"

# what the name of a schema that rejects the fields that it does not have ends with
HTTP_OPENAPI_STRICT_NAME = "Strict"

HTTP_OPENAPI_CONTENT_TYPE = "application/json"

# a pattern of a JSON schema is a search, and the one of a field is of the whole text
HTTP_OPENAPI_PATTERN = "^(?:{pattern})$"

# the JSON schema of the kinds that are not made of others
HTTP_OPENAPI_KINDS = {
	HTTP_SCHEMA_STRING: {"type": "string"},
	HTTP_SCHEMA_INTEGER: {"type": "integer"},
	HTTP_SCHEMA_NUMBER: {"type": "number"},
	HTTP_SCHEMA_BOOLEAN: {"type": "boolean"},
	HTTP_SCHEMA_DATETIME: {"type": "string", "format": "date-time"},
	HTTP_SCHEMA_DATE: {"type": "string", "format": "date"}
}

# the limits of a field that a JSON schema has, by the kind of the field
HTTP_OPENAPI_LIMITS = {
	HTTP_SCHEMA_STRING: (("min_len", "minLength"), ("max_len", "maxLength")),
	HTTP_SCHEMA_INTEGER: (("minimum", "minimum"), ("maximum", "maximum")),
	HTTP_SCHEMA_NUMBER: (("minimum", "minimum"), ("maximum", "maximum")),
	HTTP_SCHEMA_ARRAY: (("min_items", "minItems"), ("max_items", "maxItems"))
}

PATH_SEPARATOR = "/"
PARAM_PREFIX = ":"
WILDCARD_PREFIX = "*"
VALIDATOR_START = "<"
VALIDATOR_END = ">"

class HttpOpenApiNames (dict):
	"""The name of each HttpSchema that a document needs, by the schema and by if it is strict.

	A strict schema does not accept the fields that it does not have, nor the ones inside it: it is another schema in
	the document, with its own name.

	Attributes:
		reference: Where the schemas are in the document, the start of each "$ref".
	"""

	def __init__ (self, reference: str = HTTP_OPENAPI_REFERENCE):
		super ().__init__ ()
		self.reference = reference

def http_openapi_path (path: str) -> tuple:
	"""Returns a path of cerver as one of OpenAPI, with its params.

	Args:
		path: The path from the root, like "/api/items/:id<objectid>".

	Returns:
		The path, like "/api/items/{id}", and the parameters of its params.
	"""
	parts = []
	parameters = []

	for part in path.split (PATH_SEPARATOR):
		if (part.startswith ((PARAM_PREFIX, WILDCARD_PREFIX))):
			name, _, validator = part[1:].partition (VALIDATOR_START)
			schema = HTTP_OPENAPI_PARAMS.get (validator.rstrip (VALIDATOR_END), HTTP_OPENAPI_PARAM)

			parameters.append ({"name": name, "in": "path", "required": True, "schema": dict (schema)})
			part = "{" + name + "}"

		parts.append (part)

	return PATH_SEPARATOR.join (parts), parameters

def http_openapi_type (
	value_type: HttpSchemaType, value: HttpSchemaField | None, names: dict, strict: bool = False
) -> dict:
	"""Returns the JSON schema of a type of a schema.

	Args:
		value_type: The HttpSchemaType.
		value: The HttpSchemaField with its limits, None for the items of a list that do not have them.
		names: The HttpOpenApiNames of the document, a schema that it did not have is added.
		strict: True when the schemas inside do not accept the fields that they do not have.

	Returns:
		The JSON schema.
	"""
	result = None

	if (value_type.kind == HTTP_SCHEMA_OBJECT):
		result = {"$ref": names.reference + http_openapi_name (value_type.schema, names, strict)}

	elif (value_type.kind == HTTP_SCHEMA_ARRAY):
		result = {"type": "array", "items": http_openapi_items (value_type.item, value, names, strict)}

	elif (value_type.kind == HTTP_SCHEMA_CHOICE):
		result = {"enum": list (value_type.choices)}

	else:
		result = dict (HTTP_OPENAPI_KINDS[value_type.kind])

	if (value is not None):
		for limit, name in HTTP_OPENAPI_LIMITS.get (value_type.kind, ()):
			if (getattr (value, limit) is not None):
				result[name] = getattr (value, limit)

		if (value.pattern is not None):
			result["pattern"] = HTTP_OPENAPI_PATTERN.format (pattern=value.pattern)

	if (value_type.nullable):
		result = {"anyOf": [result, {"type": "null"}]}

	return result

def http_openapi_items (
	value_type: HttpSchemaType, value: HttpSchemaField | None, names: dict, strict: bool = False
) -> dict:
	"""Returns the JSON schema of the items of a list, with their limits and their description when the field has them."""
	limits = value.items if (value is not None) else None
	result = http_openapi_type (value_type, limits, names, strict)

	if ((limits is not None) and limits.description):
		result["description"] = limits.description

	return result

def http_openapi_field (value: HttpSchemaField, names: dict, strict: bool = False) -> dict:
	"""Returns the JSON schema of a field, with its default and its description."""
	result = http_openapi_type (value.type, value, names, strict)

	if (not value.is_required ()):
		result["default"] = http_schema_dump (value.default_value ())

	if (value.description):
		result["description"] = value.description

	return result

def http_openapi_name (schema: type, names: dict, strict: bool = False) -> str:
	"""Returns the name of a schema in the document, two classes with the same name have different ones."""
	result = names.get ((schema, strict))

	if (result is None):
		name = schema.__name__ + (HTTP_OPENAPI_STRICT_NAME if (strict) else "")
		result = name

		count = 1
		while (result in names.values ()):
			count += 1
			result = f"{name}{count}"

		names[(schema, strict)] = result

	return result

def http_openapi_object (schema: type, names: dict, strict: bool = False) -> dict:
	"""Returns the JSON schema of an HttpSchema."""
	result = {
		"type": "object",
		"properties": {name: http_openapi_field (value, names, strict) for name, value in schema.http_fields.items ()}
	}

	required = [name for name, value in schema.http_fields.items () if (value.is_required ())]
	if (required):
		result["required"] = required

	if (strict):
		result["additionalProperties"] = False

	description = inspect.getdoc (schema) if (schema.__doc__) else None
	if (description):
		result["description"] = description

	return result

def http_openapi_objects (names: HttpOpenApiNames) -> dict:
	"""Returns the JSON schema of every HttpSchema that has a name, also of the ones that they need."""
	result = {}

	# a schema can need another one that still has no name
	pending = True
	while (pending):
		pending = False

		for (schema, strict), name in list (names.items ()):
			if (name not in result):
				result[name] = http_openapi_object (schema, names, strict)
				pending = True

	return result

def http_openapi_schema (schema: type, strict: bool = False) -> dict:
	"""Returns the JSON schema of an HttpSchema alone, the same that the document of the service has.

	Args:
		schema: The HttpSchema.
		strict: True to not accept the fields that the schema does not have, also in the ones inside.

	Returns:
		The JSON schema, with the schemas inside in its "$defs". One that has itself inside is there too.
	"""
	names = HttpOpenApiNames (HTTP_OPENAPI_DEFINITIONS_REFERENCE)

	result = http_openapi_object (schema, names, strict)

	definitions = http_openapi_objects (names)
	if (definitions):
		result[HTTP_OPENAPI_DEFINITIONS] = definitions

	return result

def http_openapi_content (schema: dict) -> dict:
	"""Returns the content of a body with a JSON schema."""
	return {HTTP_OPENAPI_CONTENT_TYPE: {"schema": schema}}

def http_openapi_reference (schema: type, names: dict, strict: bool = False) -> dict:
	"""Returns the content of a body that is an HttpSchema."""
	return http_openapi_content ({"$ref": names.reference + http_openapi_name (schema, names, strict)})

def http_openapi_query (schema: type, names: dict) -> list:
	"""Returns the parameters of the query of a schema, a list has its items between commas."""
	result = []

	for name, value in schema.http_fields.items ():
		parameter = {"name": name, "in": "query", "required": value.is_required (), "schema": http_openapi_field (value, names)}

		if (value.description):
			parameter["description"] = value.description

		if (value.type.kind == HTTP_SCHEMA_ARRAY):
			parameter["style"] = "form"
			parameter["explode"] = False

		result.append (parameter)

	return result

def http_openapi_responses (schemas: Any, names: dict) -> dict:
	"""Returns the responses of a route: the ones that it declared, and the 400 of its body and its query."""
	result = {}

	declared = schemas.responses if (schemas is not None) else {}

	for status, schema in declared.items ():
		response = {"description": HTTP_OPENAPI_RESPONSE_DESCRIPTION.format (status=status)}
		if (schema is not None):
			response["content"] = http_openapi_reference (schema, names)

		result[str (status)] = response

	if (not declared):
		result[str (HTTP_STATUS_OK)] = {"description": HTTP_OPENAPI_RESPONSE_DESCRIPTION.format (status=HTTP_STATUS_OK)}

	validates = (schemas is not None) and ((schemas.body is not None) or (schemas.query is not None))
	if (validates and (HTTP_STATUS_BAD_REQUEST not in declared)):
		result[str (HTTP_STATUS_BAD_REQUEST)] = {
			"description": HTTP_OPENAPI_ERRORS_DESCRIPTION, "content": http_openapi_content (HTTP_OPENAPI_ERRORS)
		}

	return result

def http_openapi_operation (route: HttpGroupRoute, parameters: list, names: dict, operations: set) -> dict:
	"""Returns the operation of a route: a route without schemas has only its params and a response."""
	result = {}

	function = route.function
	schemas = getattr (function, "http_schemas", None)

	# a handler that was added as a callback has no name
	name = None if (isinstance (function, HttpHandler)) else getattr (function, "__name__", None)
	if (name):
		operation = name

		count = 1
		while (operation in operations):
			count += 1
			operation = f"{name}_{count}"

		operations.add (operation)
		result["operationId"] = operation

		description = inspect.getdoc (function) if (getattr (function, "__doc__", None)) else None
		if (description):
			result["summary"] = description.split ("\n")[0]
			result["description"] = description

	parameters = list (parameters)
	if ((schemas is not None) and (schemas.query is not None)):
		parameters += http_openapi_query (schemas.query, names)

	if (parameters):
		result["parameters"] = parameters

	if ((schemas is not None) and (schemas.body is not None)):
		result["requestBody"] = {
			"required": True, "content": http_openapi_reference (schemas.body, names, schemas.strict)
		}

	result["responses"] = http_openapi_responses (schemas, names)

	return result

def http_openapi_routes (group: HttpGroup) -> list:
	"""Returns the routes of a group and of its subgroups."""
	result = list (group.routes)

	for subgroup in group.groups:
		result += http_openapi_routes (subgroup)

	return result

class HttpOpenApi:
	"""The document of the routes of a cerver.

	Attributes:
		http_cerver: The HttpCerver.
		title: The title of the service.
		version: The version of the service, not the one of OpenAPI.
		description: What the service is.
	"""

	def __init__ (self, http_cerver: int, title: str, version: str, description: str | None = None):
		self.http_cerver = http_cerver
		self.title = title
		self.version = version
		self.description = description

		self.lock = threading.Lock ()
		self.encoded = None

		self.json = HttpJson (encode=self.encode)

	def document (self) -> dict:
		"""Returns the document with the routes that the groups of the cerver remember now.

		A route without schemas has its method, its path and its params. The ones that were not added with a group are
		not in it.
		"""
		names = HttpOpenApiNames ()
		operations = set ()
		paths = {}

		for group in http_groups.get (self.http_cerver, ()):
			for route in http_openapi_routes (group):
				path = route.full_path ()
				method = HTTP_OPENAPI_METHODS.get (route.method)

				if ((path is not None) and (method is not None)):
					path, parameters = http_openapi_path (path)
					paths.setdefault (path, {})[method] = http_openapi_operation (route, parameters, names, operations)

		info = {"title": self.title, "version": self.version}
		if (self.description):
			info["description"] = self.description

		result = {"openapi": HTTP_OPENAPI_VERSION, "info": info, "paths": paths}

		components = http_openapi_objects (names)
		if (components):
			result["components"] = {"schemas": components}

		return result

	def encode (self, data: Any) -> bytes:
		"""Returns the document as JSON, made in the first request and kept."""
		with self.lock:
			if (self.encoded is None):
				self.encoded = json.dumps (self.document ()).encode ()

			return self.encoded

	def handle (self, http_receive: int, request: int) -> None:
		"""The handler of the route of the document."""
		return None

def http_openapi (
	http_cerver: int, path: str, title: str, version: str, description: str | None = None
) -> HttpOpenApi:
	"""Adds the route that answers the OpenAPI 3.1 document of the groups of a cerver.

	Example:
		http_openapi (http_cerver, "api/openapi.json", title="Items", version="1.0")

	The document is made in the first request, with the routes that the groups have then: add them before the cerver
	starts. It shows every route, so protect this one or add it only in the tests.

	It is a route of the first API. When it is the first one, the admin routes are under it, like
	"/api/openapi.json/cerver/metrics". To keep them in the first group of a service with only groups, like
	"/api/cerver/metrics", and to give the document the authentication of a group, add it to the group (the document has
	its own route then). The admin routes never have the authentication of the group, only their own, that is off until
	http_cerver_enable_admin_routes_authentication () sets it:

		document = HttpOpenApi (http_cerver, "Items", "1.0")

		@api.get ("openapi.json")
		@document.json
		def openapi_handler (http_receive, request):
			return None

	Args:
		http_cerver: The HttpCerver.
		path: The path of the document, like "api/openapi.json".
		title: The title of the service.
		version: The version of the service.
		description: What the service is.

	Returns:
		The HttpOpenApi, its document () is also what the tools read.
	"""
	result = HttpOpenApi (http_cerver, title, version, description)

	handler = callback_wrap (result.json (result.handle), HttpHandler)

	http_cerver_route_register (http_cerver, http_route_create (REQUEST_METHOD_GET, lib_c_string (path), handler))

	return result
