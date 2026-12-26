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
from cerver.http import http_method_str, REQUEST_METHOD_PATCH
from cerver.http import jwt_alg_str, jwt_str_alg, JWT_ALG_RS256
from cerver.http.responses.core import http_send_response_body
from cerver.http import HTTP_CONTENT_TYPE_JSON, HTTP_CONTENT_TYPE_HTML
from cerver.http import http_response_create, http_response_delete
from cerver.http import http_response_set_data, http_response_set_header
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_content_disposition, http_response_fields
from cerver.lib import libc

pytestmark = [pytest.mark.unit]

EPOCH_DATE = "Thu, 01 Jan 1970 00:00:00 GMT"
OWNED_SIZE = 16

libc_malloc = libc.malloc
libc_malloc.argtypes = [ctypes.c_size_t]
libc_malloc.restype = ctypes.c_void_p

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
		assert http_method_str (REQUEST_METHOD_PATCH) == b"PATCH"

	def test_algorithm (self):
		assert jwt_alg_str (JWT_ALG_RS256) == b"RS256"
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

class TestOwnedMemory:

	@pytest.fixture
	def response (self):
		response = http_response_create (HTTP_STATUS_OK, None, 0)
		yield response
		http_response_delete (response)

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

class TestContentDisposition:

	@pytest.mark.parametrize ("filename, value", [
		("a.csv", "attachment; filename=\"a.csv\"; filename*=UTF-8''a.csv"),
		("año 1.csv", "attachment; filename=\"ano 1.csv\"; filename*=UTF-8''a%C3%B1o%201.csv"),
		("\"\\\r\n", "attachment; filename=\"____\"; filename*=UTF-8''%22%5C%0D%0A"),
		("\u5199\u771f", "attachment; filename=\"__\"; filename*=UTF-8''%E5%86%99%E7%9C%9F")
	])
	def test_the_two_names (self, filename, value):
		assert http_content_disposition (filename) == value
