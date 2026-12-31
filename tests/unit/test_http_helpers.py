"""Unit tests for the helpers of HTTP that do not need a request: dates, entity tags, proxies,
request ids, tree paths, compression, JWT values and the prebuilt responses.

Bugs these tests fixed:
- http_jwt_create () dropped a float value without an error and shared its default dict
- http_send_response () passed a JSON list to ctypes, which raised
"""

import ctypes
import pytest

from cerver.http import http_date_text, http_date_seconds, http_date_current, HTTP_DATE_LENGTH
from cerver.http import http_etag, http_etag_none_match
from cerver.http import http_proxy_network_has
from cerver.http import http_request_id_is_valid, http_request_id_generate, HTTP_REQUEST_ID_SIZE
from cerver.http import http_tree_path_error
from cerver.http import http_compression_accepts_gzip, http_compression_is_compressible
from cerver.http import http_jwt_create, http_cerver_auth_jwt_delete
from cerver.http import HttpPrebuiltResponses, HTTP_STATUS_NOT_FOUND
from cerver.http import http_route_duration_buckets, HTTP_ROUTE_STATS_DURATION_BUCKETS
from cerver.http import http_request_method_to_string, http_request_method_from_string, http_request_method_is_valid
from cerver.http import REQUEST_METHOD_PATCH, REQUEST_METHOD_MSEARCH, REQUEST_METHOD_QUERY
from cerver.http import REQUEST_METHOD_UNDEFINED, REQUEST_METHOD_SIZE
from cerver.http import jwt_alg_str, jwt_str_alg, JWT_ALG_INVAL, JWT_ALG_RS256
from cerver.http.responses import core
from cerver.http.responses.core import http_send_response_body
from cerver.http import HTTP_CONTENT_TYPE_JSON, HTTP_CONTENT_TYPE_HTML
from cerver.http import HTTP_HEADER_SET_COOKIE, HTTP_HEADER_LOCATION, HTTP_HEADER_CONTENT_TYPE
from cerver.http import HTTP_HEADER_UNDEFINED, HTTP_STATUS_OK
from cerver.http import http_response_create, http_response_delete, http_response_add_header
from cerver.http import http_response_add_custom_header_value
from cerver.http import http_response_header_set, http_response_header_add
from cerver.http import http_response_header_remove, http_response_header_count
from cerver.http import http_response_header_value
from cerver.http import http_response_header_set_with_name, http_response_header_add_with_name
from cerver.http import http_response_header_remove_with_name, http_response_header_count_with_name
from cerver.http import http_response_header_value_with_name
from cerver.http import HTTP2_PRIORITY_URGENCIES
from cerver.http import http_response_set_data
from cerver.http import http_response_set_header
from cerver.http import http_response_set_priority
from cerver.http import http_content_disposition, http_response_fields, http_response_fields_add
from cerver.http import HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE
from cerver.lib import libc

pytestmark = [pytest.mark.unit]

# the bytes of the memory that a response owns
OWNED_SIZE = 16

libc_malloc = libc.malloc
libc_malloc.argtypes = [ctypes.c_size_t]
libc_malloc.restype = ctypes.c_void_p

EPOCH_DATE = "Thu, 01 Jan 1970 00:00:00 GMT"
KNOWN_SECONDS = 784111777
KNOWN_DATE = "Sun, 06 Nov 1994 08:49:37 GMT"

class TestDates:

	def test_format (self):
		assert http_date_text (0) == EPOCH_DATE
		assert http_date_text (KNOWN_SECONDS) == KNOWN_DATE

	def test_parse (self):
		assert http_date_seconds (KNOWN_DATE) == KNOWN_SECONDS
		assert http_date_seconds ("Sunday, 06-Nov-94 08:49:37 GMT") is None

	def test_current (self):
		assert len (http_date_current ()) == HTTP_DATE_LENGTH

class TestEntityTags:

	def test_strong_tag (self):
		tag = http_etag (b"body")
		assert tag.startswith ("\"") and tag.endswith ("\"")
		assert http_etag (b"body", compressed=True) != tag

	def test_none_match (self):
		tag = http_etag (b"body").encode ("utf-8")
		assert http_etag_none_match (tag, len (tag), tag, len (tag))
		assert http_etag_none_match (b"*", 1, tag, len (tag))
		assert not http_etag_none_match (b"\"other\"", 7, tag, len (tag))

class TestProxies:

	@pytest.mark.parametrize ("cidr, ip, inside", [
		("10.0.0.0/8", "10.1.2.3", True), ("10.0.0.0/8", "11.0.0.1", False),
		("fc00::/7", "fd00::1", True), ("192.168.1.1", "192.168.1.1", True)
	])
	def test_network (self, cidr, ip, inside):
		assert http_proxy_network_has (cidr, ip) == inside

	def test_invalid_network (self):
		with pytest.raises (ValueError):
			http_proxy_network_has ("10.0.0.0/99", "10.0.0.1")

class TestRequestIds:

	def test_valid (self):
		assert http_request_id_is_valid (b"abc-123_x.y", 11)
		assert not http_request_id_is_valid (b"with space", 10)

	def test_generate (self):
		buffer = ctypes.create_string_buffer (HTTP_REQUEST_ID_SIZE)
		assert http_request_id_generate (buffer) == 0
		assert http_request_id_is_valid (buffer.value, len (buffer.value))

class TestTree:

	def test_valid_path (self):
		assert http_tree_path_error ("/users/:id<objectid>") is None

	def test_invalid_path (self):
		assert http_tree_path_error ("/users/*rest/more")

	def test_duration_buckets (self):
		buckets = http_route_duration_buckets ()
		assert len (buckets) == HTTP_ROUTE_STATS_DURATION_BUCKETS
		assert buckets == sorted (buckets)

class TestCompression:

	def test_accepts_gzip (self):
		assert http_compression_accepts_gzip (b"gzip, br", 8)
		assert not http_compression_accepts_gzip (b"gzip;q=0", 8)

	def test_compressible (self):
		assert http_compression_is_compressible (b"application/json", 16)
		assert not http_compression_is_compressible (b"image/png", 9)

class TestNames:

	def test_method (self):
		assert http_request_method_to_string (REQUEST_METHOD_PATCH) == b"PATCH"
		assert http_request_method_to_string (REQUEST_METHOD_MSEARCH) == b"M-SEARCH"
		assert http_request_method_to_string (REQUEST_METHOD_QUERY) == b"QUERY"
		assert http_request_method_to_string (REQUEST_METHOD_UNDEFINED) == b"Undefined"

	def test_method_from_its_name (self):
		assert http_request_method_from_string (b"PATCH") == REQUEST_METHOD_PATCH
		assert http_request_method_from_string (b"M-SEARCH") == REQUEST_METHOD_MSEARCH
		assert http_request_method_from_string (b"NOPE") == REQUEST_METHOD_UNDEFINED
		assert http_request_method_from_string (None) == REQUEST_METHOD_UNDEFINED

	def test_methods_of_llhttp (self):
		# the 34 methods of HTTP and QUERY, without PRI and the RTSP methods (34 to 45)
		valid = [method for method in range (REQUEST_METHOD_SIZE) if http_request_method_is_valid (method)]
		assert len (valid) == 35
		assert valid[-1] == REQUEST_METHOD_QUERY
		assert not any (http_request_method_is_valid (method) for method in range (34, 46))
		assert not http_request_method_is_valid (REQUEST_METHOD_UNDEFINED)

	def test_algorithm (self):
		assert jwt_alg_str (JWT_ALG_RS256) == b"RS256"
		assert jwt_alg_str (JWT_ALG_INVAL + 1) == jwt_alg_str (JWT_ALG_INVAL) == b"Invalid"
		assert jwt_str_alg (b"RS256") == JWT_ALG_RS256

class TestJwtValues:

	def test_supported_values (self):
		http_cerver_auth_jwt_delete (http_jwt_create ({"id": "1", "count": 2, "admin": True}))

	@pytest.mark.parametrize ("value", [1.5, None, [1]])
	def test_unsupported_value (self, value):
		with pytest.raises (TypeError):
			http_jwt_create ({"value": value})

class TestResponses:

	@pytest.mark.parametrize ("body, expected, content_type", [
		({"a": 1}, b"{\"a\": 1}", HTTP_CONTENT_TYPE_JSON),
		([1, 2], b"[1, 2]", HTTP_CONTENT_TYPE_JSON),
		("ñ", "ñ".encode ("utf-8"), HTTP_CONTENT_TYPE_HTML),
		(None, b"", HTTP_CONTENT_TYPE_HTML)
	])
	def test_body (self, body, expected, content_type):
		assert http_send_response_body (body, HTTP_CONTENT_TYPE_HTML) == (expected, content_type)

	def test_prebuilt (self):
		responses = HttpPrebuiltResponses ()
		responses.add ("not_found", HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})
		responses.add ("not_found", HTTP_STATUS_NOT_FOUND, {"error": "Replaced!"})

		assert len (responses.responses) == 1

		responses.delete ()
		assert not responses.responses

FIRST_COOKIE = b"session=first; Path=/"
SECOND_COOKIE = b"theme=dark; Path=/"

# longer than the 256 bytes that a header of a response had
LONG_VALUE = b"v" * 700

class TestResponseHeaders:
	"""The headers of a response are a list since cerver 2.1b-11: a header can be repeated,
	it can have any name, and a value that would end its line is rejected."""

	@pytest.fixture
	def response (self):
		response = http_response_create (HTTP_STATUS_OK, None, 0)
		assert response

		yield response

		http_response_delete (response)

	def test_repeated (self, response):
		assert http_response_header_add (response, HTTP_HEADER_SET_COOKIE, FIRST_COOKIE) == 0
		assert http_response_header_add (response, HTTP_HEADER_SET_COOKIE, SECOND_COOKIE) == 0

		assert http_response_header_count (response, HTTP_HEADER_SET_COOKIE) == 2
		assert http_response_header_value (response, HTTP_HEADER_SET_COOKIE) == FIRST_COOKIE
		assert http_response_header_value (response, HTTP_HEADER_SET_COOKIE, 1) == SECOND_COOKIE
		assert http_response_header_value (response, HTTP_HEADER_SET_COOKIE, 2) is None
		assert http_response_header_value (response, HTTP_HEADER_LOCATION) is None

	def test_set_replaces (self, response):
		assert http_response_header_add (response, HTTP_HEADER_SET_COOKIE, FIRST_COOKIE) == 0
		assert http_response_header_add (response, HTTP_HEADER_SET_COOKIE, SECOND_COOKIE) == 0
		assert http_response_header_set (response, HTTP_HEADER_SET_COOKIE, b"only=one") == 0

		assert http_response_header_count (response, HTTP_HEADER_SET_COOKIE) == 1
		assert http_response_header_value (response, HTTP_HEADER_SET_COOKIE) == b"only=one"

	def test_add_header_keeps_replacing (self, response):
		assert http_response_add_header (response, HTTP_HEADER_LOCATION, b"/first") == 0
		assert http_response_add_header (response, HTTP_HEADER_LOCATION, b"/second") == 0
		assert http_response_header_count (response, HTTP_HEADER_LOCATION) == 1
		assert http_response_header_value (response, HTTP_HEADER_LOCATION) == b"/second"

		assert http_response_add_custom_header_value (response, HTTP_HEADER_LOCATION, "/third") == 0
		assert http_response_header_count (response, HTTP_HEADER_LOCATION) == 1
		assert http_response_header_value (response, HTTP_HEADER_LOCATION) == b"/third"

	def test_remove (self, response):
		assert http_response_header_add (response, HTTP_HEADER_SET_COOKIE, FIRST_COOKIE) == 0
		assert http_response_header_add (response, HTTP_HEADER_LOCATION, b"/home") == 0
		assert http_response_header_add (response, HTTP_HEADER_SET_COOKIE, SECOND_COOKIE) == 0

		assert http_response_header_remove (response, HTTP_HEADER_SET_COOKIE) == 2
		assert http_response_header_remove (response, HTTP_HEADER_SET_COOKIE) == 0
		assert http_response_header_count (response, HTTP_HEADER_SET_COOKIE) == 0
		assert http_response_header_value (response, HTTP_HEADER_LOCATION) == b"/home"

	# the response frees them, so the memory of a Python object can not be used
	@pytest.mark.parametrize ("setter", [http_response_set_data, http_response_set_header])
	@pytest.mark.parametrize ("value", [b"bytes", "text", bytearray (b"bytes"), ctypes.create_string_buffer (b"bytes")])
	def test_owned_memory_is_not_of_python (self, response, setter, value):
		with pytest.raises (ctypes.ArgumentError):
			setter (response, value, 1)

	@pytest.mark.parametrize ("setter", [http_response_set_data, http_response_set_header])
	@pytest.mark.parametrize ("kind", [int, ctypes.c_void_p])
	def test_owned_memory_of_malloc (self, response, setter, kind):
		setter (response, kind (libc_malloc (OWNED_SIZE)), OWNED_SIZE)

		# it frees the one before
		setter (response, kind (libc_malloc (OWNED_SIZE)), OWNED_SIZE)
		setter (response, None, 0)

	@pytest.mark.parametrize ("urgency, incremental, value", [
		(0, False, b"u=0, i=?0"), (HTTP2_PRIORITY_URGENCIES - 1, True, b"u=7, i")
	])
	def test_priority (self, response, urgency, incremental, value):
		assert http_response_set_priority (response, 1, not incremental) == 0
		assert http_response_set_priority (response, urgency, incremental) == 0

		assert http_response_header_count_with_name (response, b"priority") == 1
		assert http_response_header_value_with_name (response, b"priority") == value

	def test_priority_out_of_its_range (self, response):
		assert http_response_set_priority (response, HTTP2_PRIORITY_URGENCIES, False) == 1
		assert http_response_set_priority (None, 0, False) == 1
		assert http_response_header_count_with_name (response, b"priority") == 0

	def test_with_name (self, response):
		assert http_response_header_add_with_name (response, b"X-Trace", b"one") == 0
		assert http_response_header_add_with_name (response, b"x-trace", b"two") == 0

		assert http_response_header_count_with_name (response, b"X-TRACE") == 2
		assert http_response_header_value_with_name (response, "x-Trace") == b"one"
		assert http_response_header_value_with_name (response, "x-Trace", 1) == b"two"
		assert http_response_header_value_with_name (response, "X-Other") is None

		assert http_response_header_set_with_name (response, b"X-Trace", b"three") == 0
		assert http_response_header_count_with_name (response, b"x-trace") == 1
		assert http_response_header_value_with_name (response, b"X-TRACE") == b"three"

		assert http_response_header_remove_with_name (response, b"x-trace") == 1
		assert http_response_header_count_with_name (response, b"X-Trace") == 0

	def test_known_name_is_its_type (self, response):
		assert http_response_header_add_with_name (response, b"content-type", b"text/plain") == 0

		assert http_response_header_count (response, HTTP_HEADER_CONTENT_TYPE) == 1
		assert http_response_header_value (response, HTTP_HEADER_CONTENT_TYPE) == b"text/plain"
		assert http_response_header_value_with_name (response, "Content-Type") == b"text/plain"

	@pytest.mark.parametrize ("value", [
		b"/home\r\nSet-Cookie: stolen=1", b"/home\nX-Other: 1", b"/home\r"
	])
	def test_value_that_ends_its_line_is_rejected (self, response, value):
		assert http_response_header_add (response, HTTP_HEADER_LOCATION, value) == 1
		assert http_response_header_set (response, HTTP_HEADER_LOCATION, value) == 1
		assert http_response_add_header (response, HTTP_HEADER_LOCATION, value) == 1
		assert http_response_add_custom_header_value (response, HTTP_HEADER_LOCATION, value) == 1
		assert http_response_header_add_with_name (response, b"X-Trace", value) == 1

		assert http_response_header_count (response, HTTP_HEADER_LOCATION) == 0
		assert http_response_header_count_with_name (response, b"X-Trace") == 0

	@pytest.mark.parametrize ("name", [b"", b"X Trace", b"X-Trace:", b"X-Trace\r\n"])
	def test_name_that_is_not_a_token_is_rejected (self, response, name):
		assert http_response_header_add_with_name (response, name, b"one") == 1
		assert http_response_header_set_with_name (response, name, b"one") == 1

	@pytest.mark.parametrize ("name", [b"Connection", b"content-length", b"TRANSFER-ENCODING"])
	def test_name_that_only_cerver_sets_is_rejected (self, response, name):
		count = http_response_header_count_with_name (response, name)

		assert http_response_header_add_with_name (response, name, b"1") == 1
		assert http_response_header_set_with_name (response, name, b"1") == 1
		assert http_response_header_count_with_name (response, name) == count

	def test_undefined_header_is_rejected (self, response):
		assert http_response_header_add (response, HTTP_HEADER_UNDEFINED, b"one") == 1
		assert http_response_add_header (response, HTTP_HEADER_UNDEFINED, b"one") == 1

	def test_long_value_is_complete (self, response):
		assert http_response_add_header (response, HTTP_HEADER_SET_COOKIE, LONG_VALUE) == 0
		assert http_response_header_value (response, HTTP_HEADER_SET_COOKIE) == LONG_VALUE

class TestFields:

	def test_the_values (self):
		assert http_response_fields (None) == []
		assert http_response_fields ({"location": "/ñ", b"Age": 4, "Set-Cookie": [b"a=1", "b=2"]}) == [
			(b"location", "/ñ".encode ("utf-8")), (b"Age", b"4"), (b"Set-Cookie", b"a=1"), (b"Set-Cookie", b"b=2")
		]

	@pytest.mark.parametrize ("headers, error", [
		({"X Other": "value"}, ValueError), ({"X-Other:": "value"}, ValueError), ({"X-Other\n": "value"}, ValueError), ({"X" * 129: "value"}, ValueError), ({"": "value"}, ValueError), ({"Content-Type\0x": "value"}, ValueError), ({"Location": "a\r"}, ValueError),
		({"Location": b"a\nb"}, ValueError), ({"Location": "a\0"}, ValueError), ({"Location": None}, TypeError),
		({"content-length": 1}, ValueError), ({"Connection": "close"}, ValueError), ({"server": "other"}, ValueError), ({"Transfer-Encoding": "chunked"}, ValueError)
	])
	def test_a_header_that_can_not_be_sent (self, headers, error):
		with pytest.raises (error):
			http_response_fields (headers)

	def test_a_header_without_a_constant (self):
		response = http_response_create (HTTP_STATUS_OK, None, 0)
		http_response_fields_add (response, http_response_fields ({"X-Other": ["one", "two"]}))

		assert http_response_header_count_with_name (response, b"x-other") == 2
		assert http_response_header_value_with_name (response, b"X-Other", 1) == b"two"

		http_response_delete (response)

	@pytest.mark.parametrize ("is_new", (False, True))
	def test_the_header_that_does_not_fit_is_named_and_the_ones_before_it_stay (self, is_new):
		response = http_response_create (HTTP_STATUS_OK, None, 0)
		fields = http_response_fields ({f"X-Number-{number}": "v" * 1000 for number in range (20)})

		with pytest.raises (ValueError, match="The headers do not fit in the response, from X-Number-16$"):
			http_response_fields_add (response, fields, is_new)

		assert [http_response_header_count_with_name (response, name) for name, _ in fields] == [1] * 16 + [0] * 4

		http_response_delete (response)

	@pytest.mark.parametrize ("is_new, held", ((False, 0), (True, 16)))
	def test_the_gil_is_only_kept_for_the_headers_that_always_fit (self, monkeypatch, is_new, held):
		fields = http_response_fields ({f"X-Number-{number:02}": "v" * 32 for number in range (40)})
		calls = []

		def record (name: str):
			original = getattr (core, name)

			def add (*arguments) -> int:
				calls.append (name)
				return original (*arguments)

			monkeypatch.setattr (core, name, add)

		record ("http_response_header_add_held")
		record ("http_response_header_add_with_name")

		response = http_response_create (HTTP_STATUS_OK, None, 0)
		http_response_fields_add (response, fields, is_new)

		# each line has 47 bytes, and 768 always fit
		assert calls == ["http_response_header_add_held"] * held + ["http_response_header_add_with_name"] * (40 - held)
		assert [http_response_header_value_with_name (response, name) for name, _ in fields] == [value for _, value in fields]

		http_response_delete (response)

	def test_the_kept_headers_fit_with_the_smallest_limit (self):
		assert core.HEADERS_SURE_SIZE + 256 == HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE

	def test_a_name_with_an_error_is_an_error_each_time (self):
		for _ in range (2):
			for name in ("X Other", "Content-Length", "\n"):
				with pytest.raises (ValueError):
					http_response_fields ({name: "value"})

class TestContentDisposition:

	@pytest.mark.parametrize ("filename, value", [
		("a.csv", "attachment; filename=\"a.csv\"; filename*=UTF-8''a.csv"),
		("año 1.csv", "attachment; filename=\"ano 1.csv\"; filename*=UTF-8''a%C3%B1o%201.csv"),
		("\"\\\r\n", "attachment; filename=\"____\"; filename*=UTF-8''%22%5C%0D%0A"),
		("\u5199\u771f", "attachment; filename=\"__\"; filename*=UTF-8''%E5%86%99%E7%9C%9F")
	])
	def test_the_two_names (self, filename, value):
		assert http_content_disposition (filename) == value
