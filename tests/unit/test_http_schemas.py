"""Unit tests for http/schemas.py - the schemas of the data of a route.

A body is strict, because the document of the service promises the type of each field: a text is not a number, a
bool is not an integer, a null is not a missing value, and a NaN is not a JSON. The texts of a query are converted.
"""

import pytest
from datetime import date
from datetime import datetime
from datetime import timezone
from typing import Literal
from typing import Optional

from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HTTP_STATUS_NOT_FOUND
from cerver.http import HTTP_STATUS_OK
from cerver.http import HttpJson
from cerver.http import HttpResult
from cerver.http import REQUEST_METHOD_GET
from cerver.http.decorators import HttpGroup
from cerver.http.decorators import http_group_function_check
from cerver.http.openapi import http_openapi_schema
from cerver.http.schemas import HTTP_SCHEMA_MAX_DEPTH
from cerver.http.schemas import HTTP_SCHEMA_MAX_ERRORS
from cerver.http.schemas import HTTP_SCHEMA_NAME_SIZE
from cerver.http.schemas import HttpSchema
from cerver.http.schemas import HttpSchemaError
from cerver.http.schemas import field
from cerver.http.schemas import http_body
from cerver.http.schemas import http_query
from cerver.http.schemas import http_response
from cerver.http.schemas import http_schema_json
from cerver.http.schemas import http_schemas_result

pytestmark = [pytest.mark.unit]

REQUIRED = "Field {} is required."
INVALID = "Field {} is invalid."

class Size (HttpSchema):
	width: int = field (minimum=1, maximum=100)
	height: int = 1

class Item (HttpSchema):
	name: str = field (min_len=1, max_len=8)
	price: float = field (minimum=0)
	count: int = 0
	active: bool = True
	kind: Literal ["box", "bag", 3] = "box"
	tags: list [str] = field (default=list, max_items=3)
	notes: str | None = None
	size: Size | None = None
	sizes: list [Size] = field (default=list)
	created: datetime | None = None
	day: date | None = None

class Tree (HttpSchema):
	value: int
	child: "Tree | None" = None

class Query (HttpSchema):
	limit: int = field (default=20, minimum=1, maximum=100)
	ratio: float = 1.0
	all: bool = False
	kind: Literal ["box", 3] = "box"
	ids: list [int] = field (default=list, max_items=3)
	since: date | None = None
	name: str | None = None

def errors_of (schema, data, **arguments):
	with pytest.raises (HttpSchemaError) as raised:
		schema.parse (data, **arguments)

	return raised.value.errors

def tree (levels):
	data = {"value": levels}
	for level in range (levels - 1, 0, -1):
		data = {"value": level, "child": data}

	return data

class TestTypes:
	def test_a_valid_body_has_its_values_and_its_defaults (self):
		item = Item.parse ({"name": "one", "price": 2})

		assert (item.name, item.price, item.count, item.active, item.kind) == ("one", 2.0, 0, True, "box")
		assert isinstance (item.price, float)
		assert (item.tags, item.notes, item.size, item.sizes) == ([], None, None, [])

	def test_a_default_that_is_a_function_is_a_new_value_each_time (self):
		assert Item.parse ({"name": "a", "price": 1}).tags is not Item.parse ({"name": "a", "price": 1}).tags

	def test_all_the_errors_come_together (self):
		errors = errors_of (Item, {"price": "5", "count": True, "tags": "a"})

		assert errors == {
			"name": REQUIRED.format ("name"), "price": INVALID.format ("price"),
			"count": INVALID.format ("count"), "tags": INVALID.format ("tags")
		}

	@pytest.mark.parametrize ("name, value", [
		("name", 5), ("name", ["a"]), ("name", {}), ("name", True),
		("price", "5"), ("price", True), ("price", [1]),
		("count", "5"), ("count", True), ("count", 5.5), ("count", []),
		("active", 1), ("active", "true"), ("active", 0),
		("tags", "a,b"), ("tags", {}), ("tags", [1]), ("tags", [None]),
		("size", []), ("size", "x"), ("sizes", {}), ("sizes", [1]),
		("created", 5), ("created", "yesterday"), ("day", "2026-13-01"), ("day", 20261201)
	])
	def test_a_body_does_not_convert (self, name, value):
		data = {"name": "one", "price": 1}
		data[name] = value

		errors = errors_of (Item, data)

		assert len (errors) == 1
		assert next (iter (errors)).split (".")[0] == name

	def test_an_integer_takes_a_number_without_decimals (self):
		assert Item.parse ({"name": "a", "price": 1, "count": 5.0}).count == 5

	@pytest.mark.parametrize ("value", [float ("nan"), float ("inf"), float ("-inf"), 10 ** 400])
	def test_a_number_is_finite (self, value):
		assert errors_of (Item, {"name": "a", "price": value}) == {"price": INVALID.format ("price")}

	def test_an_integer_has_no_size_of_its_own (self):
		assert Item.parse ({"name": "a", "price": 1, "count": 10 ** 400}).count == 10 ** 400

	def test_a_null_is_only_for_a_field_with_none (self):
		assert Item.parse ({"name": "a", "price": 1, "notes": None}).notes is None
		assert errors_of (Item, {"name": None, "price": 1}) == {"name": INVALID.format ("name")}
		assert errors_of (Item, {"name": "a", "price": 1, "tags": None}) == {"tags": INVALID.format ("tags")}

	def test_given_tells_a_null_from_a_missing_field (self):
		item = Item.parse ({"name": "a", "price": 1, "notes": None})

		assert item.given ("notes") and item.given ("name")
		assert not item.given ("size")
		assert not item.given ("other")

	def test_the_limits (self):
		assert "name" in errors_of (Item, {"name": "", "price": 1})
		assert "name" in errors_of (Item, {"name": "123456789", "price": 1})
		assert Item.parse ({"name": "12345678", "price": 0}).price == 0
		assert errors_of (Item, {"name": "a", "price": -0.1}) == {"price": "Field price must be between 0 and None."}
		assert errors_of (Item, {"name": "a", "price": 1, "tags": ["a", "b", "c", "d"]}) == {
			"tags": "Field tags must have between None and 3 items."
		}

	def test_the_limits_of_a_list_are_not_the_ones_of_its_items (self):
		class Numbers (HttpSchema):
			values: list [int] = field (min_items=1, max_items=2)

		assert Numbers.parse ({"values": [100, 200]}).values == [100, 200]

	def test_a_choice_is_of_the_same_type (self):
		assert Item.parse ({"name": "a", "price": 1, "kind": 3}).kind == 3
		assert "kind" in errors_of (Item, {"name": "a", "price": 1, "kind": "3"})
		assert "kind" in errors_of (Item, {"name": "a", "price": 1, "kind": 3.0})
		assert errors_of (Item, {"name": "a", "price": 1, "kind": True}) == {
			"kind": "Field kind must be one of box, bag, 3."
		}

	def test_the_dates (self):
		item = Item.parse ({"name": "a", "price": 1, "created": "2026-12-25T18:00:00+00:00", "day": "2026-12-25"})

		assert item.created == datetime (2026, 12, 25, 18, tzinfo=timezone.utc)
		assert item.day == date (2026, 12, 25)

	@pytest.mark.parametrize ("value", [
		"2026-12-25", "20261225T100000", "2026-W52-5T10:00:00", "2026-12-25T10", "2026-12-25T24:00:00", "2026-13-01T00:00:00"
	])
	def test_a_datetime_is_a_date_and_a_time (self, value):
		assert errors_of (Item, {"name": "a", "price": 1, "created": value}) == {"created": INVALID.format ("created")}

	def test_a_datetime_with_its_zone (self):
		for value in ("2026-12-25T18:00:00Z", "2026-12-25T18:00:00.250z", "2026-12-25t12:00:00-06:00"):
			item = Item.parse ({"name": "a", "price": 1, "created": value})
			assert item.created.astimezone (timezone.utc).hour == 18

		assert Item.parse ({"name": "a", "price": 1, "created": "2026-12-25T18:00:00"}).created.tzinfo is None

	@pytest.mark.parametrize ("value, microsecond", [
		("2026-12-25T18:00:00.5Z", 500000), ("2026-12-25T18:00:00.25Z", 250000), ("2026-12-25T18:00:00.1234Z", 123400),
		("2026-12-25T18:00:00.12345+00:00", 123450), ("2026-12-25 18:00:00.123456", 123456)
	])
	def test_a_fraction_of_any_number_of_digits (self, value, microsecond):
		assert Item.parse ({"name": "a", "price": 1, "created": value}).created.microsecond == microsecond

	@pytest.mark.parametrize ("value", ["2026-12-25T10:00:00+00:99", "2026-12-25T10:00:00+24:00", "2026-12-25T10:00:00+0000"])
	def test_a_zone_that_is_not_one (self, value):
		assert errors_of (Item, {"name": "a", "price": 1, "created": value}) == {"created": INVALID.format ("created")}

	@pytest.mark.parametrize ("value", ["20261225", "2026-W52-5", "2026-12-25T00:00:00", " 2026-12-25"])
	def test_a_date_is_only_a_date (self, value):
		assert errors_of (Item, {"name": "a", "price": 1, "day": value}) == {"day": INVALID.format ("day")}

	def test_a_date_with_a_zone_against_a_limit_without_one_is_invalid (self):
		class Event (HttpSchema):
			start: datetime = field (minimum=datetime (2026, 1, 1))

		assert errors_of (Event, {"start": "2026-12-25T18:00:00+00:00"}) == {"start": INVALID.format ("start")}

	def test_the_errors_have_the_path_of_their_field (self):
		errors = errors_of (Item, {
			"name": "a", "price": 1, "tags": ["a", 2], "size": {"width": 0}, "sizes": [{"width": 1}, {"height": "x"}]
		})

		assert errors == {
			"tags.1": INVALID.format ("tags.1"),
			"size.width": "Field size.width must be between 1 and 100.",
			"sizes.1.width": REQUIRED.format ("sizes.1.width"),
			"sizes.1.height": INVALID.format ("sizes.1.height")
		}

	def test_a_schema_inside_another (self):
		item = Item.parse ({"name": "a", "price": 1, "size": {"width": 2}, "sizes": [{"width": 3, "height": 4}]})

		assert (item.size.width, item.size.height) == (2, 1)
		assert item.sizes == [Size (width=3, height=4)]

	def test_the_data_is_an_object (self):
		for data in (None, [], "text", 5):
			assert errors_of (Item, data) == {"body": INVALID.format ("body")}

class TestSizes:
	def test_the_errors_have_a_limit (self):
		class Numbers (HttpSchema):
			values: list [str]

		errors = errors_of (Numbers, {"values": [0] * 100000})

		assert len (errors) == HTTP_SCHEMA_MAX_ERRORS

	def test_the_unknown_fields_have_a_limit_and_their_names_are_cut (self):
		data = {"width": 1, **{f"k{number}": 1 for number in range (1000)}, "n" * 100000: 1}

		errors = errors_of (Size, data, strict=True)

		assert len (errors) <= HTTP_SCHEMA_MAX_ERRORS
		assert max (len (name) for name in errors) <= HTTP_SCHEMA_NAME_SIZE
		assert max (len (message) for message in errors.values ()) < (HTTP_SCHEMA_NAME_SIZE + 64)

	def test_a_long_text_does_not_reach_its_pattern (self):
		class Code (HttpSchema):
			value: str = field (max_len=8, pattern="(a+)+b")

		assert errors_of (Code, {"value": "a" * 64}) == {"value": "Field value must be between None and 8 characters long."}

	def test_a_pattern_is_of_ascii_like_the_one_of_the_document (self):
		class Code (HttpSchema):
			value: str = field (pattern="\\d{4}")

		assert Code.parse ({"value": "1234"}).value == "1234"
		assert errors_of (Code, {"value": "\u0661\u0662\u0663\u0664"}) == {"value": INVALID.format ("value")}

	def test_a_text_that_can_not_be_sent_is_not_one (self):
		assert errors_of (Item, {"name": "\ud800", "price": 1}) == {"name": INVALID.format ("name")}

TAG = field (min_len=1, max_len=5, pattern="[a-z]+", description="A word.")

class Limited (HttpSchema):
	tags: list [str] = field (default=list, max_items=3, items=TAG)
	names: list [str | None] = field (default=list, items=TAG)
	scores: list [int] = field (default=list, items=field (minimum=0, maximum=10))
	ratios: list [float] | None = field (default=None, items=field (maximum=1))
	days: list [date] = field (default=list, items=field (minimum=date (2026, 1, 1)))
	groups: list [list [str]] = field (default=list, items=field (min_items=1, max_items=2, items=TAG))
	sizes: list [Size] = field (default=list, items=field (description="A size."))

class TestItems:
	def test_the_items_that_are_between_their_limits (self):
		data = {
			"tags": ["a", "abcde"], "names": [None, "a"], "scores": [0, 10], "ratios": [1.0], "days": ["2026-01-01"],
			"groups": [["a"], ["a", "b"]], "sizes": [{"width": 1, "height": 1}]
		}

		assert Limited.parse (data).dump () == data

	@pytest.mark.parametrize ("name, value, path", [
		("tags", ["a", ""], "tags.1"), ("tags", ["abcdef"], "tags.0"), ("tags", ["a", "b", "C"], "tags.2"), ("tags", ["a", 5], "tags.1"),
		("names", [None, ""], "names.1"), ("scores", [0, 11], "scores.1"), ("scores", [-1], "scores.0"), ("ratios", [1.5], "ratios.0"),
		("days", ["2025-12-31"], "days.0"), ("groups", [["a"], []], "groups.1"), ("groups", [["a"], ["a", "b", "c"]], "groups.1"),
		("groups", [["a"], ["a", "B"]], "groups.1.1")
	])
	def test_an_item_out_of_its_limits_has_its_place (self, name, value, path):
		assert list (errors_of (Limited, {name: value})) == [path]

	def test_the_error_of_an_item_says_its_limits (self):
		errors = errors_of (Limited, {"tags": ["abcdef"], "scores": [11]})

		assert ("1" in errors["tags.0"]) and ("5" in errors["tags.0"])
		assert ("0" in errors["scores.0"]) and ("10" in errors["scores.0"])

	def test_the_size_of_the_list_goes_before_its_items (self):
		assert list (errors_of (Limited, {"tags": ["", "", "", ""]})) == ["tags"]

	def test_the_errors_of_the_items_stop_at_the_most_of_a_request (self):
		assert len (errors_of (Limited, {"scores": [11] * 1000})) == HTTP_SCHEMA_MAX_ERRORS

	def test_the_items_of_a_query (self):
		class Tags (HttpSchema):
			tags: list [str] = field (default=list, items=TAG)

		assert Tags.parse ({"tags": "a,b"}, convert=True).tags == ["a", "b"]
		assert list (errors_of (Tags, {"tags": "a,,B"}, convert=True)) == ["tags.1", "tags.2"]
		assert Tags.parse ({"tags": ""}, convert=True).tags == []

	def test_the_limits_of_the_items_can_be_of_two_fields (self):
		assert Limited.http_fields["tags"].items.name == "tags"
		assert Limited.http_fields["names"].items.name == "names"
		assert (TAG.name, TAG.type) == (None, None)

	def test_a_field_of_two_schemas_has_the_type_of_each_one (self):
		shared = field (default=list, items=field (max_len=2))

		class First (HttpSchema):
			tags: list [str] = shared

		class Second (HttpSchema):
			names: list [str | None] = shared

		with pytest.raises (TypeError):
			type ("Bad", (HttpSchema, ), {"__annotations__": {"value": list [int]}, "value": shared})

		assert (First.http_fields["tags"].name, Second.http_fields["names"].name) == ("tags", "names")
		assert First.parse ({"tags": ["ab"]}).tags == ["ab"]
		assert list (errors_of (First, {"tags": [None]})) == ["tags.0"]
		assert Second.parse ({"names": [None]}).names == [None]

	def test_a_schema_inherits_the_limits_of_the_items (self):
		class More (Limited):
			other: int = 0

		assert list (errors_of (More, {"tags": ["abcdef"]})) == ["tags.0"]

	def test_the_error_of_the_class_says_that_the_limit_is_of_the_items (self):
		with pytest.raises (TypeError, match="items of the field tags"):
			type ("Bad", (HttpSchema, ), {"__annotations__": {"tags": list [str]}, "tags": field (max_items=1, items=field (minimum=1))})

	def test_the_document_has_the_limits_of_the_items (self):
		properties = http_openapi_schema (Limited)["properties"]
		tag = {"type": "string", "minLength": 1, "maxLength": 5, "pattern": "^(?:[a-z]+)$"}

		assert properties["tags"] == {"type": "array", "items": {**tag, "description": "A word."}, "maxItems": 3, "default": []}
		assert properties["names"]["items"] == {"anyOf": [tag, {"type": "null"}], "description": "A word."}
		assert properties["scores"]["items"] == {"type": "integer", "minimum": 0, "maximum": 10}
		assert properties["ratios"]["anyOf"][0]["items"] == {"type": "number", "maximum": 1}
		assert properties["groups"]["items"] == {
			"type": "array", "items": {**tag, "description": "A word."}, "minItems": 1, "maxItems": 2
		}
		assert properties["sizes"]["items"] == {"$ref": "#/$defs/Size", "description": "A size."}

	def test_the_items_that_can_not_have_limits_fail_with_the_class (self):
		for annotation, limits in (
			(str, field (max_len=1)), (list [int], field (max_len=1)), (list [str], field (minimum=1)), (list [str], field (max_items=1)),
			(list [Size], field (max_len=1)), (list [str], field (items=field ())), (list [list [str]], field (max_len=1))
		):
			with pytest.raises (TypeError):
				type ("Bad", (HttpSchema, ), {"__annotations__": {"value": annotation}, "value": field (items=limits)})

	def test_the_items_are_a_field_without_a_default (self):
		for items in ({"max_len": 1}, str, 5, field (default="a"), field (default=None)):
			with pytest.raises (TypeError):
				field (items=items)

class TestStrict:
	def test_a_field_that_is_not_of_the_schema_is_ignored (self):
		assert not hasattr (Item.parse ({"name": "a", "price": 1, "other": 1}), "other")

	def test_strict_rejects_it_also_inside (self):
		errors = errors_of (Item, {"name": "a", "price": 1, "other": 1, "size": {"width": 1, "depth": 2}}, strict=True)

		assert errors == {"other": "Field other is unknown.", "size.depth": "Field size.depth is unknown."}

class TestDepth:
	def test_eight_levels_are_read (self):
		parsed = Tree.parse (tree (HTTP_SCHEMA_MAX_DEPTH))

		for _ in range (HTTP_SCHEMA_MAX_DEPTH - 1):
			parsed = parsed.child

		assert (parsed.value, parsed.child) == (HTTP_SCHEMA_MAX_DEPTH, None)

	def test_nine_levels_are_an_error (self):
		path = ".".join (["child"] * HTTP_SCHEMA_MAX_DEPTH)

		assert errors_of (Tree, tree (HTTP_SCHEMA_MAX_DEPTH + 1)) == {path: INVALID.format (path)}

class TestJson:
	def test_a_body (self):
		assert http_schema_json (b'{"a": [1, 2.5, "x", null, true]}') == {"a": [1, 2.5, "x", None, True]}

	@pytest.mark.parametrize ("body", [
		None, b"", b"{", b"\xff", b'{"a": NaN}', b'{"a": Infinity}', b'{"a": -Infinity}', b'{"a": 1e400}',
		b'{"a": -1e400}', b'{"a": ' + b"9" * 5000 + b"}", b"[" * 100000
	])
	def test_what_is_not_a_json (self, body):
		with pytest.raises (ValueError):
			http_schema_json (body)

class TestQuery:
	def test_the_texts_are_converted (self):
		query = Query.parse (
			{"limit": "5", "ratio": "0.5", "all": "true", "kind": "3", "ids": "1,2,3", "since": "2026-12-25", "name": "a"},
			convert=True
		)

		assert (query.limit, query.ratio, query.all, query.kind) == (5, 0.5, True, 3)
		assert (query.ids, query.since, query.name) == ([1, 2, 3], date (2026, 12, 25), "a")

	def test_an_empty_value_is_a_missing_one (self):
		query = Query.parse ({"limit": "", "ids": ""}, convert=True)

		assert (query.limit, query.ids) == (20, [])
		assert not query.given ("limit")

	@pytest.mark.parametrize ("name, value", [
		("limit", "five"), ("limit", "5.5"), ("limit", "0"), ("limit", "101"), ("limit", "0x10"), ("limit", "1_0"),
		("ratio", "nan"), ("ratio", "inf"), ("ratio", "1e400"), ("ratio", "x"),
		("limit", "\u0663"), ("limit", " 5"), ("limit", "5\n"), ("limit", "+5"), ("ratio", "\u0661.\u0665"),
		("ratio", " 1"), ("ratio", "+1"), ("ratio", "1."), ("ratio", ".5"), ("since", "20261225"), ("since", "2026-W52-5"),
		("all", "maybe"), ("kind", "bag"), ("ids", "1,x"), ("ids", "1,2,3,4"), ("ids", "1,,2"), ("since", "today")
	])
	def test_a_text_that_is_not_of_its_type (self, name, value):
		errors = errors_of (Query, {name: value}, convert=True)

		assert len (errors) == 1
		assert next (iter (errors)).split (".")[0] == name

	def test_a_schema_inside_can_not_be_in_a_query (self):
		with pytest.raises (TypeError):
			http_query (Item)

		class Lists (HttpSchema):
			values: list [list [int]]

		with pytest.raises (TypeError):
			http_query (Lists)

class TestClasses:
	def test_a_type_that_a_schema_does_not_have_fails_with_the_class (self):
		for annotation in (dict, bytes, list, set [str], int | str, Optional [int] | str, Literal [1.5], "Missing"):
			with pytest.raises (TypeError):
				type ("Bad", (HttpSchema, ), {"__annotations__": {"value": annotation}})

	def test_a_default_that_every_request_would_share_fails_with_the_class (self):
		for annotation, default in ((list [str], []), (list [str], field (default=[])), (Size | None, Size (width=1))):
			with pytest.raises (TypeError):
				type ("Bad", (HttpSchema, ), {"__annotations__": {"value": annotation}, "value": default})

	def test_a_limit_of_another_type_fails_with_the_class (self):
		for annotation, limits in ((int, {"min_len": 1}), (str, {"minimum": 1}), (str, {"max_items": 1}), (bool, {"maximum": 1})):
			with pytest.raises (TypeError):
				type ("Bad", (HttpSchema, ), {"__annotations__": {"value": annotation}, "value": field (**limits)})

	def test_a_name_of_the_schema_itself_fails_with_the_class (self):
		with pytest.raises (TypeError):
			type ("Bad", (HttpSchema, ), {"__annotations__": {"given": bool}})

	def test_the_typing_forms (self):
		class Forms (HttpSchema):
			one: Optional [int] = None
			two: "list [str]" = field (default=list)

		assert Forms.parse ({"one": 1, "two": ["a"]}).dump () == {"one": 1, "two": ["a"]}

	def test_a_schema_inherits_the_fields_of_its_base (self):
		class Big (Size):
			depth: int = 2

		assert list (Big.http_fields) == ["width", "height", "depth"]
		assert list (Size.http_fields) == ["width", "height"]
		assert Big.parse ({"width": 1}).dump () == {"width": 1, "height": 1, "depth": 2}

	def test_the_values_of_python (self):
		size = Size (width=5)

		assert (size.width, size.height, size.given ("width"), size.given ("height")) == (5, 1, True, False)
		assert "width=5" in repr (size)

		for values in ({}, {"width": 1, "depth": 1}):
			with pytest.raises (TypeError):
				Size (**values)

	def test_dump_is_what_a_json_has (self):
		item = Item (name="a", price=1.5, size=Size (width=1), sizes=[Size (width=2)], day=date (2026, 12, 25))

		dumped = item.dump ()

		assert dumped["size"] == {"width": 1, "height": 1}
		assert dumped["sizes"] == [{"width": 2, "height": 1}]
		assert dumped["day"] == "2026-12-25"

class TestDecorators:
	def handler (self, http_receive, request, **values):
		return values

	def test_the_decorators_share_one_handler (self):
		decorated = http_response (None, status=HTTP_STATUS_NOT_FOUND) (http_response (Size) (self.handler))
		same = http_body (Item, strict=True) (http_query (Query) (decorated))

		assert same is decorated
		assert same.__wrapped__ == self.handler

		schemas = same.http_schemas
		assert (schemas.body, schemas.strict, schemas.query) == (Item, True, Query)
		assert schemas.responses == {HTTP_STATUS_OK: Size, HTTP_STATUS_NOT_FOUND: None}

	def test_what_is_not_a_schema (self):
		for decorator in (http_body, http_query, http_response):
			with pytest.raises (TypeError):
				decorator (dict)

		with pytest.raises (TypeError):
			http_body (Item ())

	def test_the_schemas_go_below_the_json (self):
		with pytest.raises (TypeError):
			http_body (Item) (HttpJson () (self.handler))

	def test_a_handler_with_schemas_needs_the_json (self):
		decorated = http_body (Item) (self.handler)

		with pytest.raises (TypeError):
			http_group_function_check (decorated)

		with pytest.raises (TypeError):
			HttpGroup (1).add (REQUEST_METHOD_GET, "/", decorated)

		with pytest.raises (TypeError):
			HttpGroup (1).get ("/") (decorated)

		http_group_function_check (HttpJson () (decorated))
		http_group_function_check (self.handler)

	def test_what_a_handler_returns_is_what_a_json_has (self):
		size = Size (width=1)

		assert http_schemas_result (size) == {"width": 1, "height": 1}
		assert http_schemas_result ([size]) == [{"width": 1, "height": 1}]
		assert http_schemas_result (HttpResult (size, status=HTTP_STATUS_CREATED)).data == {"width": 1, "height": 1}
		assert http_schemas_result ({"a": 1}) == {"a": 1}
		assert http_schemas_result (None) is None
