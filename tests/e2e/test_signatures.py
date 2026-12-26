"""Signed links and signed requests: what is signed, and what a real cerver answers to a link that is not valid."""

import json
import pytest
import time
from urllib.parse import parse_qsl
from urllib.parse import urlencode

from cerver.http import HTTP_CONTENT_TYPE_TXT
from cerver.http import HTTP_ROUTE_MODIFIER_MULTI_PART
from cerver.http import HTTP_SIGNED_FORBIDDEN
from cerver.http import HTTP_SIGNED_URL_HEADERS
from cerver.http import HTTP_STATUS_FORBIDDEN
from cerver.http import HTTP_STATUS_NOT_FOUND
from cerver.http import HTTP_STATUS_OK
from cerver.http import HTTP_STATUS_UNSUPPORTED_MEDIA_TYPE
from cerver.http import HttpResult
from cerver.http import HttpSchema
from cerver.http import SIGNATURE_HEADER_KEY
from cerver.http import SIGNATURE_HEADER_SIGNATURE
from cerver.http import SIGNATURE_HEADER_TIME
from cerver.http import SIGNATURE_REQUEST_MARGIN
from cerver.http import SignatureKeys
from cerver.http import http_body
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_response_stream_send
from cerver.http import http_signed_request
from cerver.http import http_signed_url
from cerver.http import signature_query
from cerver.http import signature_text
from cerver.http import signed_request_headers
from cerver.http import signed_request_verify
from cerver.http import signed_url
from cerver.http import signed_url_verify
from cerver.testing import HttpTestClient

pytestmark = [pytest.mark.e2e]

NEW_SECRET = "n" * 32
OLD_SECRET = b"o" * 40
OTHER_SECRET = "x" * 32

keys = SignatureKeys ({"2026-12": NEW_SECRET, "2026-11": OLD_SECRET})
old_keys = SignatureKeys ({"2026-11": OLD_SECRET})
other_keys = SignatureKeys ({"2026-12": OTHER_SECRET})

NOW = 1798000000

# what cerver answers to a path of no route
NO_ROUTE = {"msg": "HTTP Cerver!"}

class Event (HttpSchema):
	name: str

calls = []

def create_service (port: int) -> int:
	service = http_cerver_configuration ("signatures", port=port, n_threads=4)
	api = http_group (http_cerver_get (service), "api")

	@api.get ("/reports/:id/file")
	@http_json
	@http_signed_url (keys)
	def report_file (http_receive, request):
		calls.append ("file")
		return {"file": True}

	@api.get ("/reports/:id/cached")
	@http_json
	@http_signed_url (keys)
	def report_cached (http_receive, request):
		return HttpResult ({"file": True}, headers={"cache-control": "no-store"})

	@api.get ("/reports/:id/stream")
	@http_signed_url (keys)
	def report_stream (http_receive, request):
		calls.append ("stream")
		http_response_stream_send (
			http_receive, iter ([b"one", b"two"]), content_type=HTTP_CONTENT_TYPE_TXT, headers=HTTP_SIGNED_URL_HEADERS
		)

	@api.post ("/events")
	@http_json
	@http_signed_request (keys)
	@http_body (Event)
	def event_create (http_receive, request, body: Event):
		calls.append (body.name)
		return {"event": body.name}

	@api.delete ("/events/:id")
	@http_signed_request (keys, margin=10)
	def event_delete (http_receive, request):
		calls.append ("delete")
		http_response_stream_send (http_receive, iter ([b"deleted"]), content_type=HTTP_CONTENT_TYPE_TXT)

	@api.post ("/uploads", modifier=HTTP_ROUTE_MODIFIER_MULTI_PART)
	@http_json
	@http_signed_request (keys)
	def upload_create (http_receive, request):
		calls.append ("upload")
		return {"upload": True}

	return service

@pytest.fixture (scope="module")
def client ():
	with HttpTestClient (create_service) as test_client:
		yield test_client

@pytest.fixture (autouse=True)
def records ():
	calls.clear ()

def changed (link: str, **values) -> str:
	"""Returns a link with other values in its query."""
	path, query = link.split ("?")
	pairs = [(name, values.pop (name, value)) for name, value in parse_qsl (query)]

	return path + "?" + urlencode (pairs + list (values.items ()))

def forbidden (response) -> bool:
	return (response.status == HTTP_STATUS_FORBIDDEN) and (response.json () == HTTP_SIGNED_FORBIDDEN)

class TestKeys:
	def test_a_short_secret_is_not_accepted (self):
		for secret in ("s" * 31, b"s" * 31, ""):
			with pytest.raises (ValueError):
				SignatureKeys ({"one": secret})

	def test_the_ids (self):
		for key_id in ("", "a b", "a&b", "a" * 65, 5, None):
			with pytest.raises (ValueError):
				SignatureKeys ({key_id: NEW_SECRET})

		with pytest.raises (ValueError):
			SignatureKeys ({})

	def test_the_first_one_signs_and_all_verify (self):
		assert keys.first == "2026-12"

		text = signature_text ("a")
		assert keys.verify ("2026-11", text, old_keys.signature ("2026-11", text))
		assert not keys.verify ("2026-12", text, old_keys.signature ("2026-11", text))
		assert not keys.verify ("other", text, keys.signature ("2026-12", text))
		assert not keys.verify ("2026-12", text, None)
		assert not keys.verify ("2026-12", text, "ñ")

class TestText:
	def test_each_part_goes_after_its_length (self):
		assert signature_text ("ab", b"c", "") == b"2:ab1:c0:"
		assert signature_text ("a", "bc") != signature_text ("ab", "c")
		assert signature_text ("ñ") == b"2:\xc3\xb1"

	def test_the_query_is_in_order_and_without_its_signature (self):
		assert signature_query ([("b", "2"), ("a", "1"), ("signature", "x")], "signature") == signature_text ("a", "1", "b", "2")
		assert signature_query ([("signature", "x")]) == signature_text ("signature", "x")
		assert signature_query ([("a", "1&b=2")]) != signature_query ([("a", "1"), ("b", "2")])

class TestLinks:
	def test_a_link (self):
		link = signed_url (keys, "/api/reports/42/file", expires=60, query={"b": "2", "a": "x y&z"}, now=NOW)
		path, query = link.split ("?")

		assert path == "/api/reports/42/file"
		assert dict (parse_qsl (query)) | {"signature": ""} == {
			"b": "2", "a": "x y&z", "expires": str (NOW + 60), "key": "2026-12", "signature": ""
		}

		assert signed_url_verify (keys, "GET", path, query, now=NOW + 59)
		assert signed_url_verify (keys, "HEAD", path, query, now=NOW)
		assert not signed_url_verify (keys, "GET", path, query, now=NOW + 60)
		assert not signed_url_verify (keys, "POST", path, query, now=NOW)
		assert not signed_url_verify (keys, "GET", "/api/reports/43/file", query, now=NOW)
		assert not signed_url_verify (other_keys, "GET", path, query, now=NOW)
		assert not signed_url_verify (keys, "GET", path, None, now=NOW)
		assert not signed_url_verify (keys, "GET", path, "", now=NOW)

	def test_the_order_of_the_query_does_not_matter (self):
		path, query = signed_url (keys, "/a", query={"b": "2", "a": "1"}, now=NOW).split ("?")

		assert signed_url_verify (keys, "GET", path, "&".join (reversed (query.split ("&"))), now=NOW)

	@pytest.mark.parametrize ("values", [
		{"a": "2"}, {"other": "1"}, {"expires": str (NOW + 9999)}, {"key": "2026-11"}, {"key": "other"},
		{"signature": "0" * 64}, {"signature": ""}, {"expires": "x"}, {"expires": "-1"}, {"expires": "9" * 13}
	])
	def test_a_changed_link_is_not_valid (self, values):
		path, query = changed (signed_url (keys, "/a", query={"a": "1"}, now=NOW), **values).split ("?")

		assert not signed_url_verify (keys, "GET", path, query, now=NOW)

	def test_a_repeated_value_of_the_signature_is_not_valid (self):
		path, query = signed_url (keys, "/a", now=NOW).split ("?")

		for name in ("expires", "key", "signature"):
			assert not signed_url_verify (keys, "GET", path, f"{query}&{name}=1", now=NOW)

	def test_an_old_key_still_verifies (self):
		path, query = signed_url (old_keys, "/a", now=NOW).split ("?")

		assert signed_url_verify (keys, "GET", path, query, now=NOW)

	def test_the_query_is_signed_as_it_arrives_and_not_decoded (self):
		path, query = signed_url (keys, "/a", query={"file": "a.pdf"}, now=NOW).split ("?")

		assert signed_url_verify (keys, "GET", path, query, now=NOW)

		# only the link as it was made is valid, although cerver decodes these to the same names and values
		assert not signed_url_verify (keys, "GET", path, query.replace ("file=", "%66ile="), now=NOW)
		assert not signed_url_verify (keys, "GET", path, query.replace ("a.pdf", "%61.pdf"), now=NOW)

	def test_the_case_of_an_encoded_byte_is_part_of_the_link (self):
		path, query = signed_url (keys, "/a", query={"file": "a/b"}, now=NOW).split ("?")

		assert "file=a%2Fb" in query
		assert signed_url_verify (keys, "GET", path, query, now=NOW)
		assert not signed_url_verify (keys, "GET", path, query.replace ("%2F", "%2f"), now=NOW)
		assert not signed_url_verify (keys, "GET", path, query.replace ("%2F", "/"), now=NOW)

	def test_a_piece_without_its_assign_is_not_an_empty_value (self):
		path, query = signed_url (keys, "/a", query={"x": ""}, now=NOW).split ("?")

		assert query.startswith ("x=&")
		assert signed_url_verify (keys, "GET", path, query, now=NOW)
		assert not signed_url_verify (keys, "GET", path, query.replace ("x=&", "x&"), now=NOW)

	def test_a_repeated_name_is_not_valid (self):
		path, query = signed_url (keys, "/a", query={"a": "1"}, now=NOW).split ("?")

		assert not signed_url_verify (keys, "GET", path, query + "&a=1", now=NOW)
		assert not signed_url_verify (keys, "GET", path, query + "&", now=NOW)

		with pytest.raises (ValueError):
			signed_url (keys, "/a", query=[("a", "1"), ("a", "2")])

	def test_the_values_are_encoded_once (self):
		link = signed_url (keys, "/a", query={"name": "a b&c=d+e"}, now=NOW)
		path, query = link.split ("?")

		assert "name=a+b%26c%3Dd%2Be&" in query
		assert signed_url_verify (keys, "GET", path, query, now=NOW)
		assert not signed_url_verify (keys, "GET", path, query.replace ("a+b", "a%20b"), now=NOW)

	def test_a_link_of_a_head_is_not_the_one_of_its_get (self):
		path, query = signed_url (keys, "/a", method="HEAD", now=NOW).split ("?")

		assert signed_url_verify (keys, "HEAD", path, query, now=NOW)
		assert not signed_url_verify (keys, "GET", path, query, now=NOW)

	def test_a_secret_is_a_text_or_bytes (self):
		for secret in (64, 64.5, None, ["s" * 32]):
			with pytest.raises ((ValueError, TypeError)):
				SignatureKeys ({"one": secret})

		assert SignatureKeys ({"one": bytearray (b"s" * 32)}).first == "one"

	def test_what_can_not_be_signed (self):
		with pytest.raises (ValueError):
			signed_url (keys, "/a?b=1")

		for name in ("expires", "key", "signature"):
			with pytest.raises (ValueError):
				signed_url (keys, "/a", query={name: "1"})

class TestRequests:
	def test_a_request (self):
		headers = signed_request_headers (keys, "post", "/api/events", query={"a": "1"}, body="{}", now=NOW)

		assert sorted (headers) == sorted ([SIGNATURE_HEADER_TIME, SIGNATURE_HEADER_KEY, SIGNATURE_HEADER_SIGNATURE])

		def verify (method="POST", path="/api/events", query="a=1", body=b"{}", now=NOW, **changes):
			return signed_request_verify (keys, method, path, query, body, {**headers, **changes}, now=now)

		assert verify ()
		assert verify (now=NOW + SIGNATURE_REQUEST_MARGIN) and verify (now=NOW - SIGNATURE_REQUEST_MARGIN)
		assert not verify (now=NOW + SIGNATURE_REQUEST_MARGIN + 1)
		assert not verify (now=NOW - SIGNATURE_REQUEST_MARGIN - 1)
		assert not verify (method="PUT")
		assert not verify (method="HEAD")
		assert not verify (path="/api/event")
		assert not verify (query="a=2")
		assert not verify (query=None)
		assert not verify (body=b"{ }")
		assert not verify (body=None)
		assert not verify (**{SIGNATURE_HEADER_TIME: str (NOW + 1)})
		assert not verify (**{SIGNATURE_HEADER_TIME: None})
		assert not verify (**{SIGNATURE_HEADER_KEY: "2026-11"})
		assert not verify (**{SIGNATURE_HEADER_KEY: None})
		assert not verify (**{SIGNATURE_HEADER_SIGNATURE: None})

	def test_a_value_named_signature_in_the_query_of_a_request_is_signed (self):
		headers = signed_request_headers (keys, "GET", "/a", query={"signature": "1"}, now=NOW)

		assert signed_request_verify (keys, "GET", "/a", "signature=1", b"", headers, now=NOW)
		assert not signed_request_verify (keys, "GET", "/a", "signature=2", b"", headers, now=NOW)
		assert not signed_request_verify (keys, "GET", "/a", "", b"", headers, now=NOW)

	def test_the_signature_of_a_link_is_not_the_one_of_a_request (self):
		path, query = signed_url (keys, "/a", expires=0, now=NOW).split ("?")
		values = dict (parse_qsl (query))

		headers = {
			SIGNATURE_HEADER_TIME: values["expires"], SIGNATURE_HEADER_KEY: values["key"],
			SIGNATURE_HEADER_SIGNATURE: values["signature"]
		}

		assert not signed_request_verify (keys, "GET", path, query, b"", headers, now=NOW)

class TestCerver:
	def test_a_signed_link_runs_its_handler (self, client):
		response = client.get (signed_url (keys, "/api/reports/42/file", query={"name": "a b"}))

		assert (response.status, response.json ()) == (HTTP_STATUS_OK, {"file": True})
		assert response.headers["Referrer-Policy"] == "no-referrer"
		assert response.headers["Cache-Control"] == "private"
		assert calls == ["file"]

	def test_an_encoded_name_is_another_query_for_cerver (self, client):
		link = signed_url (keys, "/api/reports/42/file", query={"name": "a"})

		assert client.get (link).status == HTTP_STATUS_OK
		assert forbidden (client.get (link.replace ("name=a", "%6Eame=a")))
		assert forbidden (client.get (link.replace ("name=a", "name=%61")))

	@pytest.mark.parametrize ("change", [
		("/api/reports/", "/api//reports/"), ("/api/reports/", "//api/reports/"), ("/42/", "/43/../42/"),
		("/42/", "/42/./"), ("/api/", "/api/x/../"), ("/42/", "/43/"), ("/42/", "/42/../43/"), ("/42/", "/42//43/"),
		("/42/", "/%34%32/"), ("/file", "/%66ile"), ("/file", "/file/"), ("/file", "/cached"),
		("/api/reports/42/file", "/api/reports/42/file/../cached")
	])
	def test_a_path_that_is_written_in_another_way_is_not_the_link (self, client, change):
		link = signed_url (keys, "/api/reports/42/file")

		response = client.get (link.replace (*change))

		# cerver does not join slashes nor resolve "..": it is another path, or the one of no route, that cerver answers
		assert (response.status in (HTTP_STATUS_FORBIDDEN, HTTP_STATUS_NOT_FOUND)) or (response.json () == NO_ROUTE)
		assert calls == []

	def test_the_headers_that_the_handler_set_are_kept (self, client):
		response = client.get (signed_url (keys, "/api/reports/42/cached"))

		assert response.headers.get_all ("Cache-Control") == ["no-store"]
		assert response.headers["Referrer-Policy"] == "no-referrer"

	def test_the_link_of_a_get_is_the_one_of_its_head (self, client):
		assert client.head (signed_url (keys, "/api/reports/42/file")).status == HTTP_STATUS_OK

	def test_a_handler_that_sends_its_own_response (self, client):
		response = client.get (signed_url (keys, "/api/reports/42/stream"))

		assert (response.status, response.body) == (HTTP_STATUS_OK, b"onetwo")
		assert response.headers["Cache-Control"] == "private"

		assert forbidden (client.get ("/api/reports/42/stream"))
		assert calls == ["stream"]

	def test_what_is_not_valid_answers_the_same_403_and_does_not_run (self, client):
		link = signed_url (keys, "/api/reports/42/file")

		links = [
			"/api/reports/42/file",
			"/api/reports/42/file?signature=",
			signed_url (keys, "/api/reports/42/file", expires=-1),
			signed_url (other_keys, "/api/reports/42/file"),
			signed_url (keys, "/api/reports/43/file").replace ("/43/", "/42/"),
			signed_url (keys, "/api/reports/42/file", method="POST"),
			changed (link, other="1"),
			changed (link, signature="0" * 64),
			link + "&expires=99999999999"
		]

		for other in links:
			assert forbidden (client.get (other)), other

		assert calls == []

	def test_a_signed_request (self, client):
		body = json.dumps ({"name": "one"})

		response = client.post (
			"/api/events?a=1", body=body, headers=signed_request_headers (keys, "POST", "/api/events", {"a": "1"}, body)
		)

		assert (response.status, response.json ()) == (HTTP_STATUS_OK, {"event": "one"})
		assert calls == ["one"]

	def test_a_request_that_is_not_valid (self, client):
		body = json.dumps ({"name": "one"})
		headers = signed_request_headers (keys, "POST", "/api/events", body=body)

		assert forbidden (client.post ("/api/events", body=body))
		assert forbidden (client.post ("/api/events", body=body + " ", headers=headers))
		assert forbidden (client.post ("/api/events?a=1", body=body, headers=headers))
		assert forbidden (client.post (
			"/api/events", body=body, headers=signed_request_headers (other_keys, "POST", "/api/events", body=body)
		))
		assert forbidden (client.post (
			"/api/events", body=body,
			headers=signed_request_headers (keys, "POST", "/api/events", body=body, now=time.time () - 400)
		))

		assert calls == []

	def test_a_request_without_a_body_and_with_its_own_margin (self, client):
		path = "/api/events/5"

		assert client.delete (path, headers=signed_request_headers (keys, "DELETE", path)).body == b"deleted"
		assert forbidden (client.delete (path, headers=signed_request_headers (keys, "DELETE", path, now=time.time () - 60)))
		assert forbidden (client.delete (path, headers=signed_request_headers (keys, "DELETE", path, now=time.time () + 60)))

		assert calls == ["delete"]

	def test_a_multipart_request_is_rejected (self, client):
		headers = signed_request_headers (keys, "POST", "/api/uploads")

		assert forbidden (client.upload ("/api/uploads", {}, values={"name": "one"}, headers=headers))
		assert calls == []

	def test_cerver_rejects_it_before_in_a_route_that_is_not_multipart (self, client):
		headers = signed_request_headers (keys, "POST", "/api/events")

		response = client.upload ("/api/events", {}, values={"name": "one"}, headers=headers)

		assert response.status == HTTP_STATUS_UNSUPPORTED_MEDIA_TYPE
		assert calls == []
