"""Unit tests for http/url.py - the url encode and decode of cerver, and the parts of an absolute url.

Bugs these tests fixed (in cerver, src/cerver/http/url.c):
- http_url_encode (None) and http_url_decode (None) passed NULL to strlen (): a segfault
- an incomplete or invalid escape was dropped or decoded into garbage
"""

import pytest
from hypothesis import given
from hypothesis import strategies

from cerver.http import http_url_decode
from cerver.http import http_url_encode
from cerver.http import http_url_scheme_to_string
from cerver.http import url_authority
from cerver.http import url_parse
from cerver.http import HTTP_URL_HOST_SIZE
from cerver.http import HTTP_URL_TARGET_SIZE
from cerver.http import HTTP_URL_SCHEME_HTTP, HTTP_URL_SCHEME_HTTPS, HTTP_URL_SCHEME_WS, HTTP_URL_SCHEME_WSS

pytestmark = [pytest.mark.unit]

class TestUrl:

	def test_encode (self):
		assert http_url_encode (b"a file/with spaces") == b"a+file%2fwith+spaces"

	def test_decode (self):
		assert http_url_decode (b"a+file%2fwith+spaces") == b"a file/with spaces"

	def test_none (self):
		assert http_url_encode (None) is None
		assert http_url_decode (None) is None

	@pytest.mark.parametrize ("value", [b"%", b"abc%", b"%a", b"%zz", b"%g1"])
	def test_invalid_escapes_are_kept (self, value):
		assert http_url_decode (value) == value

	def test_bytes_over_ascii (self):
		assert http_url_encode ("ñ".encode ("utf-8")) == b"%c3%b1"

class TestUrlParse:

	@pytest.mark.parametrize ("text, scheme, secure, host, ipv6, port, has_port, target, authority", [
		("http://localhost", HTTP_URL_SCHEME_HTTP, False, b"localhost", False, 80, False, b"/", b"localhost"),
		("HTTPS://a.com/b?c=1", HTTP_URL_SCHEME_HTTPS, True, b"a.com", False, 443, False, b"/b?c=1", b"a.com"),
		("ws://a.com:9000?c", HTTP_URL_SCHEME_WS, False, b"a.com", False, 9000, True, b"/?c", b"a.com:9000"),
		("wss://[::1]:8443/ws", HTTP_URL_SCHEME_WSS, True, b"::1", True, 8443, True, b"/ws", b"[::1]:8443"),
		("http://a.com:80/", HTTP_URL_SCHEME_HTTP, False, b"a.com", False, 80, True, b"/", b"a.com")
	])
	def test_parts (self, text, scheme, secure, host, ipv6, port, has_port, target, authority):
		url = url_parse (text)

		assert (url.scheme, url.secure, url.host, url.ipv6) == (scheme, secure, host, ipv6)
		assert (url.port, url.has_port, url.target) == (port, has_port, target)
		assert url_authority (url) == authority

	@pytest.mark.parametrize ("text", [
		None, "", "localhost", "ftp://a.com/", "http://", "http://user@a.com/", "http://a.com/#fragment",
		"http://a.com/a b", "http://a.com/\r\nX: 1", "http://a.com/\0b", "http://a.com:99999/", "http://[::1/",
		"http://" + ("a" * HTTP_URL_HOST_SIZE)
	])
	def test_invalid (self, text):
		assert url_parse (text) is None

	# cerver 2.1b-37: the / that goes before a query without a path also has to fit, with the NUL of the target
	def test_longest_query_without_a_path (self):
		query = "?" + ("q" * (HTTP_URL_TARGET_SIZE - 3))

		assert url_parse (f"http://a.com{query}").target == f"/{query}".encode ("utf-8")
		assert url_parse (f"http://a.com{query}q") is None
		assert url_parse (f"http://a.com{query}qq") is None

	def test_scheme_names (self):
		assert http_url_scheme_to_string (HTTP_URL_SCHEME_WSS) == b"Wss"

class TestUrlFuzz:

	pytestmark = [pytest.mark.fuzz]

	@given (value=strategies.binary ().filter (lambda value: b"\x00" not in value))
	def test_decode_of_the_encode_is_the_value (self, value):
		assert http_url_decode (http_url_encode (value)) == value

	@given (value=strategies.binary ().filter (lambda value: b"\x00" not in value))
	def test_decode_never_grows (self, value):
		assert len (http_url_decode (value)) <= len (value)
