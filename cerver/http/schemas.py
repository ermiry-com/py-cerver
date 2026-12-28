"""Schemas of the data of a route: declared once with type annotations, they validate the body and the query, answer
all their errors together and describe the route.

The body is strict: a text is not a number, a bool is not an integer, and null is not the same as a missing value. The
values of a query are converted, because there everything is a text.
"""

import copy
import functools
import inspect
import json
import math
import re
import sys
import types
import typing

from datetime import date, datetime
from typing import Any, Callable

from ..types.string import string_bytes
from ..utils.utils import strtobool

from .requests.body import http_request_get_body
from .requests.values import http_request_get_query_value_string
from .results import HttpError, HttpResult, http_json_guard, http_json_reject, http_json_starts
from .status import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_OK
from .validation.common import VALIDATION_REQUIRED, VALIDATION_INVALID, VALIDATION_LENGTH
from .validation.common import VALIDATION_RANGE, VALIDATION_CHOICES, VALIDATION_ITEMS
from .validation.common import validation_error
from .validation.typed import VALIDATION_LIST_SEPARATOR

__all__ = [
	"HTTP_SCHEMA_MAX_DEPTH", "HTTP_SCHEMA_MAX_ERRORS", "HTTP_SCHEMA_NAME_SIZE",
	"HTTP_SCHEMA_MISSING", "HTTP_SCHEMA_BODY_FIELD",
	"HTTP_SCHEMA_BODY_INVALID", "HTTP_SCHEMA_UNKNOWN",
	"HTTP_SCHEMA_STRING", "HTTP_SCHEMA_INTEGER", "HTTP_SCHEMA_NUMBER", "HTTP_SCHEMA_BOOLEAN",
	"HTTP_SCHEMA_DATETIME", "HTTP_SCHEMA_DATE", "HTTP_SCHEMA_ARRAY", "HTTP_SCHEMA_CHOICE", "HTTP_SCHEMA_OBJECT",
	"HttpSchemaType", "HttpSchemaField", "HttpSchemaError", "HttpSchemaErrors", "HttpSchema", "HttpSchemas",
	"field", "http_schema_type", "http_schema_json", "http_schema_dump",
	"http_schema_request_body", "http_schema_request_query",
	"http_body", "http_query", "http_response"
]

# how many schemas can be one inside the other in the data of a request
HTTP_SCHEMA_MAX_DEPTH = 8

# how many errors a request is answered with, the validation stops there
HTTP_SCHEMA_MAX_ERRORS = 64

# how much of a name that a schema does not have is in its error
HTTP_SCHEMA_NAME_SIZE = 64

# a value that was not given, None is a value
HTTP_SCHEMA_MISSING = object ()

# the name of the error of a body that is not a JSON object
HTTP_SCHEMA_BODY_FIELD = "body"

HTTP_SCHEMA_BODY_INVALID = "The body must be a JSON object."
HTTP_SCHEMA_UNKNOWN = "Field {field} is unknown."

# the kinds of the values
HTTP_SCHEMA_STRING = "string"
HTTP_SCHEMA_INTEGER = "integer"
HTTP_SCHEMA_NUMBER = "number"
HTTP_SCHEMA_BOOLEAN = "boolean"
HTTP_SCHEMA_DATETIME = "date-time"
HTTP_SCHEMA_DATE = "date"
HTTP_SCHEMA_ARRAY = "array"
HTTP_SCHEMA_CHOICE = "choice"
HTTP_SCHEMA_OBJECT = "object"

# the kind of each simple annotation; bool goes before int, of which it is a subclass
HTTP_SCHEMA_KINDS = {
	str: HTTP_SCHEMA_STRING,
	bool: HTTP_SCHEMA_BOOLEAN,
	int: HTTP_SCHEMA_INTEGER,
	float: HTTP_SCHEMA_NUMBER,
	datetime: HTTP_SCHEMA_DATETIME,
	date: HTTP_SCHEMA_DATE
}

# the types that a choice can have
HTTP_SCHEMA_CHOICE_TYPES = (str, int, bool)

# the names that a schema uses itself
HTTP_SCHEMA_RESERVED = ("given", "dump", "parse", "http_fields", "http_given")

PATH_SEPARATOR = "."

# the numbers of a query: Python reads more than these, like "1_000", " 5", "+5" and the digits of other alphabets
INTEGER_TEXT = re.compile ("-?[0-9]+", re.ASCII)
NUMBER_TEXT = re.compile ("-?[0-9]+(\\.[0-9]+)?([eE][-+]?[0-9]+)?", re.ASCII)

# the dates of RFC 3339, the zone of a time is optional; Python reads more than these, like "20261225"
DATE_TEXT = re.compile ("[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
DATETIME_TEXT = re.compile (
	"(?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})[Tt ](?P<time>([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9])"
	"(\\.(?P<fraction>[0-9]{1,6}))?(?P<zone>[Zz]|[-+]([01][0-9]|2[0-3]):[0-5][0-9])?",
	re.ASCII
)

# Python 3.10 only reads a fraction of a second of three or of six digits
FRACTION_SIZE = 6

ZONE_UTC = "Z"
ZONE_UTC_OFFSET = "+00:00"

# the defaults that every request would share
MUTABLE_TYPES = (list, dict, set, bytearray)

TEXT_ENCODING = "utf-8"

NONE_TYPE = type (None)

class HttpSchemaType:
	"""The type of a value of a schema, made from its annotation.

	Attributes:
		kind: An HTTP_SCHEMA_* kind.
		nullable: True when null is a valid value.
		item: The HttpSchemaType of the items of an array.
		choices: The values of a choice.
		schema: The HttpSchema of an object.
	"""

	def __init__ (
		self, kind: str, nullable: bool = False,
		item: "HttpSchemaType | None" = None, choices: tuple = (), schema: Any = None
	):
		self.kind = kind
		self.nullable = nullable
		self.item = item
		self.choices = choices
		self.schema = schema

	def has_object (self) -> bool:
		"""Returns if the type is an object or an array of them, which a query can not have."""
		result = self.kind == HTTP_SCHEMA_OBJECT

		if (self.item is not None):
			result = self.item.has_object () or (self.item.kind == HTTP_SCHEMA_ARRAY)

		return result

class HttpSchemaField:
	"""A field of a schema: its default, its limits and, once its schema is created, its name and its type.

	Attributes:
		name: The name of the field.
		type: Its HttpSchemaType.
		default: The value of a missing field, or a function that returns it; HTTP_SCHEMA_MISSING when it is required.
		min_len: The shortest length of a text.
		max_len: The longest length of a text.
		minimum: The smallest number or the earliest date.
		maximum: The biggest number or the latest date.
		min_items: The fewest items of a list.
		max_items: The most items of a list.
		description: What the field is, for the documentation.
		pattern: The regular expression that a whole text matches.
		expression: The pattern, compiled.
		items: The HttpSchemaField with the limits of each item of a list.
	"""

	def __init__ (
		self, default: Any = HTTP_SCHEMA_MISSING,
		min_len: int | None = None, max_len: int | None = None,
		minimum: Any = None, maximum: Any = None,
		min_items: int | None = None, max_items: int | None = None,
		description: str | None = None, pattern: str | None = None,
		items: "HttpSchemaField | None" = None
	):
		if ((items is not None) and (not isinstance (items, HttpSchemaField))):
			raise TypeError ("The limits of the items are the ones of another field ()")

		if ((items is not None) and (not items.is_required ())):
			raise TypeError ("An item of a list does not have a default, it is always given")

		self.name = None
		self.type = None
		self.default = default
		self.min_len = min_len
		self.max_len = max_len
		self.minimum = minimum
		self.maximum = maximum
		self.min_items = min_items
		self.max_items = max_items
		self.description = description
		self.pattern = pattern
		self.expression = re.compile (pattern, re.ASCII) if (pattern is not None) else None
		self.items = items

	def is_required (self) -> bool:
		"""Returns if a request must have the field."""
		return self.default is HTTP_SCHEMA_MISSING

	def default_value (self) -> Any:
		"""Returns the value of the field when it is missing, a new one each time when the default is a function."""
		return self.default () if (callable (self.default)) else self.default

def field (
	default: Any = HTTP_SCHEMA_MISSING,
	min_len: int | None = None, max_len: int | None = None,
	minimum: Any = None, maximum: Any = None,
	min_items: int | None = None, max_items: int | None = None,
	description: str | None = None, pattern: str | None = None,
	items: HttpSchemaField | None = None
) -> Any:
	"""Returns the limits of a field of a schema.

	Example:
		class ItemInput (HttpSchema):
			name: str = field (min_len=1, max_len=120)
			tags: list [str] = field (default=list, max_items=20, items=field (min_len=1, max_len=40))

	Args:
		default: The value of a missing field, or a function that returns it like list; without it the field is required.
		min_len: The shortest length of a text.
		max_len: The longest length of a text.
		minimum: The smallest number or the earliest date.
		maximum: The biggest number or the latest date.
		min_items: The fewest items of a list.
		max_items: The most items of a list.
		description: What the field is, for the documentation.
		pattern: The regular expression that a whole text matches, like "[0-9a-f]{24}". Its classes are the ones of
			ASCII, like in the document of the service, and the length of the text is checked first. It goes to the
			document as it is, between "^(?:" and ")$": write it with what Python and JavaScript share, without the
			groups with a name of Python, "\\Z" nor flags inside it.
		items: The limits of each item of a list, another field () without a default. The path of the error of an item has
			its place, like "tags.3". The items of a list of lists have their own items. The ones of a query are not
			trimmed: in "a, b" the second one starts with a space.

	Returns:
		The HttpSchemaField.

	Raises:
		re.error: If the pattern is not a regular expression.
		TypeError: If the items are not a field () or have a default.
		ValueError: If the pattern asks for the classes of Unicode, with "(?u)".
	"""
	return HttpSchemaField (default, min_len, max_len, minimum, maximum, min_items, max_items, description, pattern, items)

class HttpSchemaError (ValueError):
	"""The data does not match its schema.

	Attributes:
		errors: The message of each error by the path of its field, like "tags.3".
	"""

	def __init__ (self, errors: dict):
		super ().__init__ (errors)
		self.errors = errors

class HttpSchemaErrors (dict):
	"""The errors of the data of a request by the path of their field, up to HTTP_SCHEMA_MAX_ERRORS of them.

	Attributes:
		count: How many errors there were, also the ones that did not fit.
	"""

	def __init__ (self):
		super ().__init__ ()
		self.count = 0

	def add (self, path: str, message: str, **values) -> None:
		"""Sets the error of a field, when there is room for one more."""
		self.count += 1

		if (len (self) < HTTP_SCHEMA_MAX_ERRORS):
			validation_error (self, path, message, **values)

	def is_full (self) -> bool:
		"""Returns if there is no room for more errors, nothing else is validated."""
		return self.count >= HTTP_SCHEMA_MAX_ERRORS

def http_schema_type_union (arguments: tuple, name: str) -> HttpSchemaType:
	"""Returns the type of a value that can be null, the only union that a schema has."""
	others = [argument for argument in arguments if (argument is not NONE_TYPE)]

	if ((len (others) != 1) or (len (others) == len (arguments))):
		raise TypeError (f"The field {name} can only be a union of one type and None")

	result = http_schema_type (others[0], name)
	result.nullable = True

	return result

def http_schema_type_choice (arguments: tuple, name: str) -> HttpSchemaType:
	"""Returns the type of a value that is one of the values of a Literal."""
	for argument in arguments:
		if (not isinstance (argument, HTTP_SCHEMA_CHOICE_TYPES)):
			raise TypeError (f"The choices of the field {name} can only be texts, integers and bools")

	return HttpSchemaType (HTTP_SCHEMA_CHOICE, choices=tuple (arguments))

def http_schema_type (annotation: Any, name: str) -> HttpSchemaType:
	"""Returns the type of an annotation.

	Args:
		annotation: A str, int, float, bool, datetime or date, a list or a Literal of them, an HttpSchema, or one of them
			with None.
		name: The name of the field, for the error.

	Returns:
		The HttpSchemaType.

	Raises:
		TypeError: If a schema does not have that type.
	"""
	result = None

	origin = typing.get_origin (annotation)
	arguments = typing.get_args (annotation)

	if (annotation in HTTP_SCHEMA_KINDS):
		result = HttpSchemaType (HTTP_SCHEMA_KINDS[annotation])

	elif (isinstance (annotation, type) and issubclass (annotation, HttpSchema)):
		result = HttpSchemaType (HTTP_SCHEMA_OBJECT, schema=annotation)

	elif ((origin is list) and (len (arguments) == 1)):
		result = HttpSchemaType (HTTP_SCHEMA_ARRAY, item=http_schema_type (arguments[0], name))

	elif (origin is typing.Literal):
		result = http_schema_type_choice (arguments, name)

	elif ((origin is typing.Union) or (origin is types.UnionType)):
		result = http_schema_type_union (arguments, name)

	else:
		raise TypeError (f"The field {name} has a type that a schema does not have: {annotation!r}")

	return result

def http_schema_annotations (schema: type) -> dict:
	"""Returns the annotations of the body of a schema, the ones that are a text are evaluated in its module."""
	result = {}

	try:
		annotations = dict (schema.__dict__.get ("__annotations__") or getattr (schema, "__annotations__", {}))

	except NameError as error:
		raise TypeError (f"A type of {schema.__name__} is not defined yet, write it between quotes: {error}") from error

	module = sys.modules.get (schema.__module__)
	names = dict (vars (module)) if (module is not None) else {}
	names[schema.__name__] = schema

	for name, annotation in annotations.items ():
		if (isinstance (annotation, str)):
			try:
				annotation = eval (annotation, names)

			except Exception as error:
				raise TypeError (f"The type of the field {name} could not be read: {annotation}") from error

		result[name] = annotation

	return result

def http_schema_limits_check (value: HttpSchemaField, name: str) -> None:
	"""Checks that the limits of a field are of its type, so they fail when the schema is created."""
	kind = value.type.kind

	limits = (
		((value.min_len, value.max_len, value.pattern), (HTTP_SCHEMA_STRING, )),
		((value.min_items, value.max_items), (HTTP_SCHEMA_ARRAY, )),
		(
			(value.minimum, value.maximum),
			(HTTP_SCHEMA_INTEGER, HTTP_SCHEMA_NUMBER, HTTP_SCHEMA_DATETIME, HTTP_SCHEMA_DATE)
		)
	)

	for values, kinds in limits:
		if ((kind not in kinds) and any (limit is not None for limit in values)):
			raise TypeError (f"A limit is not of the type of {name}")

def http_schema_field_create (value: HttpSchemaField, name: str, value_type: HttpSchemaType, label: str) -> HttpSchemaField:
	"""Returns a field with its name and its type, and the one of its items, once their limits are checked.

	It is a copy: the same field () can be the one of another schema, or of the items of another field.

	Args:
		value: The HttpSchemaField that the schema has.
		name: The name of the field.
		value_type: Its HttpSchemaType.
		label: What the field is, for the errors.
	"""
	result = copy.copy (value)
	result.name = name
	result.type = value_type

	http_schema_limits_check (result, label)

	if (result.items is not None):
		if (value_type.kind != HTTP_SCHEMA_ARRAY):
			raise TypeError (f"The limits of the items of {label} are not of a list")

		result.items = http_schema_field_create (result.items, name, value_type.item, f"the items of {label}")

	return result

class HttpSchema:
	"""The data of a route: the fields are the annotations of the class.

	Example:
		class ItemInput (HttpSchema):
			name: str = field (min_len=1, max_len=120)
			price: float = field (minimum=0)
			tags: list [str] = field (default=list, max_items=20, items=field (min_len=1, max_len=40))
			notes: str | None = None

	A field is a str, an int, a float, a bool, a datetime, a date, a list or a Literal of them, another schema, or one of
	them with None. A field without a default is required. A type that a schema does not have is a TypeError when the
	class is created, not in a request.

	Attributes:
		http_fields: The HttpSchemaField of each field by its name, of the class.
		http_given: The names of the fields that the data had, also the ones with a null.
	"""

	http_fields = {}

	def __init_subclass__ (cls, **arguments):
		super ().__init_subclass__ (**arguments)

		fields = dict (cls.http_fields)

		for name, annotation in http_schema_annotations (cls).items ():
			if (name in HTTP_SCHEMA_RESERVED):
				raise TypeError (f"A schema uses the name {name} itself, the field needs another one")

			value = cls.__dict__.get (name, HTTP_SCHEMA_MISSING)
			if (not isinstance (value, HttpSchemaField)):
				value = HttpSchemaField (value)

			if (isinstance (value.default, MUTABLE_TYPES) or isinstance (value.default, HttpSchema)):
				raise TypeError (f"Every request would share the default of the field {name}, give a function like list")

			value = http_schema_field_create (value, name, http_schema_type (annotation, name), f"the field {name}")

			# the instances have their own values
			if (name in cls.__dict__):
				delattr (cls, name)

			fields[name] = value

		cls.http_fields = fields

	def __init__ (self, **values):
		"""Creates the data from values of Python, like the one that a handler returns. They are not validated.

		Args:
			**values: The value of each field.

		Raises:
			TypeError: If a value is not of a field or a required field is missing.
		"""
		for name in values:
			if (name not in self.http_fields):
				raise TypeError (f"{type (self).__name__} does not have the field {name}")

		for name, value in self.http_fields.items ():
			if ((name not in values) and value.is_required ()):
				raise TypeError (f"{type (self).__name__} needs the field {name}")

			setattr (self, name, values[name] if (name in values) else value.default_value ())

		self.http_given = frozenset (values)

	def __repr__ (self) -> str:
		values = ", ".join (f"{name}={getattr (self, name)!r}" for name in self.http_fields)
		return f"{type (self).__name__} ({values})"

	def __eq__ (self, other: Any) -> bool:
		return (type (other) is type (self)) and (self.dump () == other.dump ())

	__hash__ = None

	def given (self, name: str) -> bool:
		"""Returns if the data had a field, also with a null: what a PATCH needs to know what to change.

		Args:
			name: The name of the field.
		"""
		return name in self.http_given

	def dump (self) -> dict:
		"""Returns the values as what a JSON has: the dates as ISO 8601 texts and the schemas as dicts."""
		return {name: http_schema_dump (getattr (self, name)) for name in self.http_fields}

	@classmethod
	def parse (cls, data: Any, strict: bool = False, convert: bool = False) -> "HttpSchema":
		"""Validates the data of a request.

		Args:
			data: The dict of a JSON object, or of the texts of a query.
			strict: True to reject the fields that the schema does not have, they are ignored otherwise.
			convert: True for the values of a query: they are texts that are converted to the type of their field.

		Returns:
			The schema with its values.

		Raises:
			HttpSchemaError: With every error of the data.
		"""
		errors = HttpSchemaErrors ()

		result = http_schema_parse (cls, data, errors, "", 1, strict, convert)

		if (errors.count):
			raise HttpSchemaError (dict (errors))

		return result

def http_schema_dump (value: Any) -> Any:
	"""Returns a value of a schema as what a JSON has.

	Args:
		value: A schema, a list or a dict with them, a date, or any other value.
	"""
	result = value

	if (isinstance (value, HttpSchema)):
		result = value.dump ()

	elif (isinstance (value, (datetime, date))):
		result = value.isoformat ()

	elif (isinstance (value, (list, tuple))):
		result = [http_schema_dump (item) for item in value]

	elif (isinstance (value, dict)):
		result = {key: http_schema_dump (item) for key, item in value.items ()}

	return result

def http_schema_path (path: str, name: Any) -> str:
	"""Returns the path of a field inside another, like "tags.3"."""
	return f"{path}{PATH_SEPARATOR}{name}" if (path) else str (name)

def http_schema_limits (value: Any, path: str, errors: dict, minimum: Any, maximum: Any, message: str) -> bool:
	"""Returns if a measure is between its limits, setting the error when it is not."""
	result = True

	try:
		outside = ((minimum is not None) and (value < minimum)) or ((maximum is not None) and (value > maximum))

	# a date with a zone against a limit without one
	except TypeError:
		outside = True
		message = VALIDATION_INVALID

	if (outside):
		result = False
		errors.add (path, message, minimum=minimum, maximum=maximum)

	return result

def http_schema_string (data: Any, value: HttpSchemaField, convert: bool) -> str:
	"""Returns a text, nothing else is one."""
	if (not isinstance (data, str)):
		raise ValueError ("not a text")

	# a text with half of a pair of utf-16 can not be sent, it is a UnicodeEncodeError: a ValueError
	data.encode (TEXT_ENCODING)

	return data

def http_schema_number_text (text: str, expression: Any) -> str:
	"""Returns the text of a number of a query, only what the document of the service says that it is."""
	if (expression.fullmatch (text) is None):
		raise ValueError ("not a number")

	return text

def http_schema_integer (data: Any, value: HttpSchemaField, convert: bool) -> int:
	"""Returns an integer: 5.0 is one like in a JSON schema, a bool and a text in a body are not."""
	result = None

	if (convert and isinstance (data, str)):
		result = int (http_schema_number_text (data, INTEGER_TEXT), 10)

	elif (isinstance (data, bool)):
		raise ValueError ("a bool is not an integer")

	elif (isinstance (data, int)):
		result = data

	elif (isinstance (data, float) and math.isfinite (data) and data.is_integer ()):
		result = int (data)

	else:
		raise ValueError ("not an integer")

	return result

def http_schema_number (data: Any, value: HttpSchemaField, convert: bool) -> float:
	"""Returns a finite number, a bool and a text in a body are not one."""
	result = None

	if (convert and isinstance (data, str)):
		result = float (http_schema_number_text (data, NUMBER_TEXT))

	elif (isinstance (data, bool) or (not isinstance (data, (int, float)))):
		raise ValueError ("not a number")

	else:
		# an integer that a float can not have is an OverflowError
		result = float (data)

	if (not math.isfinite (result)):
		raise ValueError ("not a finite number")

	return result

def http_schema_boolean (data: Any, value: HttpSchemaField, convert: bool) -> bool:
	"""Returns a bool, in a query from a truth value text."""
	result = None

	if (convert and isinstance (data, str)):
		result = bool (strtobool (data))

	elif (isinstance (data, bool)):
		result = data

	else:
		raise ValueError ("not a bool")

	return result

def http_schema_datetime (data: Any, value: HttpSchemaField, convert: bool) -> datetime:
	"""Returns the datetime of an ISO 8601 text."""
	found = DATETIME_TEXT.fullmatch (data) if (isinstance (data, str)) else None
	if (found is None):
		raise ValueError ("not a date")

	# written again as every Python reads it: 3.10 does not read the Z, nor any number of digits in the fraction
	text = found.group ("date") + "T" + found.group ("time")

	if (found.group ("fraction")):
		text += "." + found.group ("fraction").ljust (FRACTION_SIZE, "0")

	if (found.group ("zone")):
		text += found.group ("zone").upper ().replace (ZONE_UTC, ZONE_UTC_OFFSET)

	return datetime.fromisoformat (text)

def http_schema_date (data: Any, value: HttpSchemaField, convert: bool) -> date:
	"""Returns the date of an ISO 8601 text."""
	if ((not isinstance (data, str)) or (DATE_TEXT.fullmatch (data) is None)):
		raise ValueError ("not a date")

	return date.fromisoformat (data)

def http_schema_choice (data: Any, value_type: HttpSchemaType, convert: bool) -> Any:
	"""Returns the choice that the data is, None if it is not one. True is not 1: they must be of the same type."""
	result = None

	for choice in value_type.choices:
		if ((type (choice) is type (data)) and (choice == data)):
			result = choice

		elif (convert and isinstance (data, str) and (not isinstance (choice, bool)) and (str (choice) == data)):
			result = choice

	return result

# what converts the values that are not made of others
HTTP_SCHEMA_CONVERTERS = {
	HTTP_SCHEMA_STRING: http_schema_string,
	HTTP_SCHEMA_INTEGER: http_schema_integer,
	HTTP_SCHEMA_NUMBER: http_schema_number,
	HTTP_SCHEMA_BOOLEAN: http_schema_boolean,
	HTTP_SCHEMA_DATETIME: http_schema_datetime,
	HTTP_SCHEMA_DATE: http_schema_date
}

def http_schema_simple (
	data: Any, value: HttpSchemaField, value_type: HttpSchemaType, errors: dict, path: str, convert: bool, limited: bool
) -> Any:
	"""Returns a text, a number, a bool or a date with its limits, None on error."""
	result = None

	try:
		converted = HTTP_SCHEMA_CONVERTERS[value_type.kind] (data, value, convert)

		if (not limited):
			result = converted

		elif (value_type.kind == HTTP_SCHEMA_STRING):
			# the length goes first: a long text never reaches the pattern of the application
			if (not http_schema_limits (len (converted), path, errors, value.min_len, value.max_len, VALIDATION_LENGTH)):
				pass

			elif ((value.expression is not None) and (value.expression.fullmatch (converted) is None)):
				errors.add (path, VALIDATION_INVALID)

			else:
				result = converted

		elif (http_schema_limits (converted, path, errors, value.minimum, value.maximum, VALIDATION_RANGE)):
			result = converted

	except (ValueError, TypeError, OverflowError, AttributeError):
		errors.add (path, VALIDATION_INVALID)

	return result

def http_schema_array (
	data: Any, value: HttpSchemaField, value_type: HttpSchemaType,
	errors: dict, path: str, depth: int, strict: bool, convert: bool, limited: bool
) -> list | None:
	"""Returns a list with each of its items, None on error. In a query it is a text with commas."""
	result = None

	if (convert and isinstance (data, str)):
		data = data.split (VALIDATION_LIST_SEPARATOR)

	if (not isinstance (data, list)):
		errors.add (path, VALIDATION_INVALID)

	elif (
		(not limited) or
		http_schema_limits (len (data), path, errors, value.min_items, value.max_items, VALIDATION_ITEMS)
	):
		before = errors.count

		# the limits of the field are the ones of the list, its items have their own ones
		limits = value.items if (limited) else None

		items = []
		for index, item in enumerate (data):
			if (errors.is_full ()):
				break

			items.append (http_schema_value (
				item, limits or value, value_type.item, errors, http_schema_path (path, index), depth, strict, convert,
				limits is not None
			))

		if (errors.count == before):
			result = items

	return result

def http_schema_value (
	data: Any, value: HttpSchemaField, value_type: HttpSchemaType,
	errors: dict, path: str, depth: int, strict: bool, convert: bool, limited: bool = True
) -> Any:
	"""Returns a value of the type of a field, None with its error when it is not valid."""
	result = None

	if (data is None):
		if (not value_type.nullable):
			errors.add (path, VALIDATION_INVALID)

	elif (value_type.kind == HTTP_SCHEMA_OBJECT):
		result = http_schema_parse (value_type.schema, data, errors, path, depth + 1, strict, convert)

	elif (value_type.kind == HTTP_SCHEMA_ARRAY):
		result = http_schema_array (data, value, value_type, errors, path, depth, strict, convert, limited)

	elif (value_type.kind == HTTP_SCHEMA_CHOICE):
		result = http_schema_choice (data, value_type, convert)
		if (result is None):
			choices = ", ".join (str (choice) for choice in value_type.choices)
			errors.add (path, VALIDATION_CHOICES, choices=choices)

	else:
		result = http_schema_simple (data, value, value_type, errors, path, convert, limited)

	return result

def http_schema_parse (
	schema: type, data: Any, errors: dict, path: str, depth: int, strict: bool, convert: bool
) -> HttpSchema | None:
	"""Returns a schema with the values of a dict, None with its errors when one is not valid."""
	result = None

	if ((not isinstance (data, dict)) or (depth > HTTP_SCHEMA_MAX_DEPTH)):
		errors.add (path or HTTP_SCHEMA_BODY_FIELD, VALIDATION_INVALID)

	else:
		before = errors.count

		values = {}
		given = set ()

		for name, value in schema.http_fields.items ():
			if (errors.is_full ()):
				break

			field_path = http_schema_path (path, name)
			found = data.get (name, HTTP_SCHEMA_MISSING)

			# an empty value of a query is a missing one, like in the validators of a query
			if (convert and (found == "")):
				found = HTTP_SCHEMA_MISSING

			if (found is not HTTP_SCHEMA_MISSING):
				given.add (name)
				values[name] = http_schema_value (found, value, value.type, errors, field_path, depth, strict, convert)

			elif (value.is_required ()):
				errors.add (field_path, VALIDATION_REQUIRED)

			else:
				values[name] = value.default_value ()

		if (strict):
			for name in data:
				if (errors.is_full ()):
					break

				# the name is of the client: only its start is answered
				if (name not in schema.http_fields):
					errors.add (http_schema_path (path, str (name)[:max (1, HTTP_SCHEMA_NAME_SIZE - len (path) - 1)]), HTTP_SCHEMA_UNKNOWN)

		if (errors.count == before):
			result = schema.__new__ (schema)
			for name, value in values.items ():
				setattr (result, name, value)

			result.http_given = frozenset (given)

	return result

def http_schema_json_constant (text: str) -> None:
	"""Rejects the NaN and the infinities of a body, a JSON does not have them."""
	raise ValueError (f"{text} is not a JSON value")

def http_schema_json_float (text: str) -> float:
	"""Returns a number of a body, one that a float can not have is rejected and not taken as an infinity."""
	result = float (text)

	if (not math.isfinite (result)):
		raise ValueError (f"{text} is not a finite number")

	return result

def http_schema_json (body: bytes | None) -> Any:
	"""Returns the value of the JSON of a body.

	Args:
		body: The bytes of the body.

	Returns:
		The value.

	Raises:
		ValueError: If the body is missing or it is not a JSON: also with a NaN, an infinity, a number that is too big or
			more levels than what Python reads.
	"""
	if (not body):
		raise ValueError ("There is no body")

	try:
		result = json.loads (
			body.decode (TEXT_ENCODING), parse_constant=http_schema_json_constant, parse_float=http_schema_json_float
		)

	except RecursionError as error:
		raise ValueError ("The body has too many levels") from error

	return result

def http_schema_request_body (request: int, schema: type, errors: dict, strict: bool = False) -> HttpSchema | None:
	"""Returns the body of a request as its schema.

	Args:
		request: The HttpRequest.
		schema: The HttpSchema of the body.
		errors: The errors of the request, by field.
		strict: True to reject the fields that the schema does not have.

	Returns:
		The schema, None with its errors when the body is not valid.
	"""
	result = None

	try:
		data = http_schema_json (string_bytes (http_request_get_body (request)))

	except ValueError:
		data = None

	if (not isinstance (data, dict)):
		errors[HTTP_SCHEMA_BODY_FIELD] = HTTP_SCHEMA_BODY_INVALID

	else:
		found = HttpSchemaErrors ()
		result = http_schema_parse (schema, data, found, "", 1, strict, False)
		errors.update (found)

	return result

def http_schema_request_query (request: int, schema: type, errors: dict) -> HttpSchema | None:
	"""Returns the query of a request as its schema, with its texts converted.

	Args:
		request: The HttpRequest.
		schema: The HttpSchema of the query.
		errors: The errors of the request, by field.

	Returns:
		The schema, None with its errors when a value is not valid.
	"""
	data = {}

	for name in schema.http_fields:
		value = http_request_get_query_value_string (request, name)
		if (value is not None):
			data[name] = value

	found = HttpSchemaErrors ()
	result = http_schema_parse (schema, data, found, "", 1, False, True)
	errors.update (found)

	return result

class HttpSchemas:
	"""The schemas of a handler, what its decorators left in it.

	Attributes:
		function: The function of the application.
		body: The HttpSchema of the body, or None.
		strict: True when the body rejects the fields that its schema does not have.
		query: The HttpSchema of the query, or None.
		responses: The HttpSchema of the response of each status, None for one without a body.
	"""

	def __init__ (self, function: Callable):
		self.function = function
		self.body = None
		self.strict = False
		self.query = None
		self.responses = {}

	def call (self, http_receive: int, request: int) -> Any:
		"""Calls the function with its validated data, and returns what it returned as what a JSON has.

		Raises:
			HttpError: A 400 with every error of the body and of the query.
		"""
		errors = {}
		values = {}

		if (self.query is not None):
			values["query"] = http_schema_request_query (request, self.query, errors)

		if (self.body is not None):
			values["body"] = http_schema_request_body (request, self.body, errors, self.strict)

		if (errors):
			# the function does not run: with an Idempotency-Key, the client can correct its data and use it again
			error = HttpError (HTTP_STATUS_BAD_REQUEST, {"errors": errors})
			http_json_reject (error.result)

			raise error

		http_json_starts (self.function)
		result = self.function (http_receive, request, **values)

		# what an async function returns is not awaited here, who called does it
		return http_schemas_awaited (result) if (inspect.isawaitable (result)) else http_schemas_result (result)

def http_schemas_result (result: Any) -> Any:
	"""Returns what a handler returned with its schemas as what a JSON has."""
	if (isinstance (result, HttpResult)):
		result.data = http_schema_dump (result.data)

	elif (isinstance (result, (HttpSchema, list, tuple))):
		result = http_schema_dump (result)

	return result

async def http_schemas_awaited (awaitable: Any) -> Any:
	"""Returns what an async handler returned with its schemas as what a JSON has."""
	return http_schemas_result (await awaitable)

def http_schemas (function: Callable) -> Callable:
	"""Returns the handler of a function with schemas: the same one for each of its decorators.

	Raises:
		TypeError: If the function is already below the decorator of the JSON.
	"""
	result = function

	if (getattr (function, "http_json", None) is not None):
		raise TypeError ("The schemas of a handler go below the decorator of the JSON")

	if (getattr (function, "http_schemas", None) is None):
		schemas = HttpSchemas (function)

		@functools.wraps (function)
		def handler (http_receive: int, request: int) -> Any:
			return schemas.call (http_receive, request)

		handler.http_schemas = schemas

		result = http_json_guard (handler)

	return result

def http_schema_check (schema: Any) -> None:
	"""Checks that what a decorator got is a schema."""
	if (not (isinstance (schema, type) and issubclass (schema, HttpSchema))):
		raise TypeError (f"{schema!r} is not an HttpSchema")

def http_body (schema: type, strict: bool = False) -> Callable:
	"""Returns a decorator of a handler that gets its validated JSON body as body.

	Example:
		@api.post ("/")
		@http_json
		@http_body (ItemInput)
		def item_create (http_receive, request, body: ItemInput):
			return HttpResult (create (body), status=HTTP_STATUS_CREATED)

	It goes below the decorator of the JSON, that answers its errors: a 400 with {"errors": {field: message}}, all of
	them together.

	Args:
		schema: The HttpSchema of the body.
		strict: True to reject the fields that the schema does not have, they are ignored otherwise.

	Returns:
		The decorator.
	"""
	http_schema_check (schema)

	def decorator (function: Callable) -> Callable:
		handler = http_schemas (function)
		handler.http_schemas.body = schema
		handler.http_schemas.strict = strict
		return handler

	return decorator

def http_query (schema: type) -> Callable:
	"""Returns a decorator of a handler that gets its validated query as query.

	Example:
		class ItemsQuery (HttpSchema):
			limit: int = field (default=20, minimum=1, maximum=100)
			tags: list [str] = field (default=list)

		@api.get ("/")
		@http_json
		@http_query (ItemsQuery)
		def items_all (http_receive, request, query: ItemsQuery):
			return items_get (query.limit, query.tags)

	The values are converted from their texts, a list has its items between commas. An empty value is a missing one.

	Args:
		schema: The HttpSchema of the query, without other schemas inside.

	Returns:
		The decorator.

	Raises:
		TypeError: If the schema has another one inside, or a list of lists.
	"""
	http_schema_check (schema)

	for value in schema.http_fields.values ():
		if (value.type.has_object ()):
			raise TypeError (f"The field {value.name} can not be in a query")

	def decorator (function: Callable) -> Callable:
		handler = http_schemas (function)
		handler.http_schemas.query = schema
		return handler

	return decorator

def http_response (schema: type | None, status: int = HTTP_STATUS_OK) -> Callable:
	"""Returns a decorator that declares what a handler answers with a status, for the documentation.

	Example:
		@api.get ("/:id<objectid>")
		@http_json
		@http_response (Item)
		@http_response (None, status=HTTP_STATUS_NOT_FOUND)
		def item_info (http_receive, request):
			return Item (name="one", price=1.5)

	A handler can return a schema, a list of them or an HttpResult with one: it is answered as its JSON. What it
	returns is not validated.

	Args:
		schema: The HttpSchema of the body of the response, None for one that is not described.
		status: The status of that response.

	Returns:
		The decorator.
	"""
	if (schema is not None):
		http_schema_check (schema)

	def decorator (function: Callable) -> Callable:
		handler = http_schemas (function)
		handler.http_schemas.responses[status] = schema
		return handler

	return decorator
