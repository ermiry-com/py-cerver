"""A started web server of pycerver, with the groups API, against real HTTP requests.

Bugs these tests fixed:
- http_send_response () counted the Content-Length in characters, so a body with accents
  was sent with a shorter length and the client read it truncated
- http_send_response () without a body raised TypeError from len (None)
- redirect () sent the Location escaped as HTML, "&" as "&amp;", which is another url
- http_request_get_body_json () of a request without a body raised: NULL pointer access
- a handler that raised closed the connection without a response, now cerver answers it with 500
"""

import json
import os
import pytest
import socket
import struct
import time

from cerver.http import HTTP_MULTI_PART_SAVED_NAME_MAX_SIZE

from e2e.conftest import SERVER_ADDRESS
from e2e.conftest import SERVER_PORT
from e2e.conftest import e2e_raw
from e2e.conftest import e2e_request

pytestmark = [pytest.mark.e2e]

UNICODE_TEXT = "ñandú, añejo y café"

REDIRECT_LOCATION = "/api/e2e/next?a=1&b=<2>"
LONG_VALUE = "v" * 4096

OBJECTID = "507f1f77bcf86cd799439011"

# the video of the server and what it sends for a range without an end
VIDEO_CONTENT = bytes (range (1 << 6))
VIDEO_CHUNK_SIZE = 1 << 4

ALLOWED_ORIGIN = "http://allowed.com"
UNKNOWN_ORIGIN = "http://unknown.com"

BOUNDARY = "----PyCerverBoundary7MA4YWxk"

# longer than the 255 bytes where cerver cut the filename of a part before 2.0b-82
LONG_FILENAME_SIZE = 300

GONE_REQUEST = b"GET /api/e2e/gone HTTP/1.1\r\nHost: localhost\r\n\r\n"

# the handler starts to wait before the client leaves
GONE_START_SECONDS = 0.3
GONE_WAIT_SECONDS = 8
GONE_POLL_SECONDS = 0.05

# SO_LINGER without lingering: close () resets the connection
LINGER_RESET = struct.pack ("ii", 1, 0)

def _multipart (filename: str, content: bytes) -> bytes:
	return (
		f"--{BOUNDARY}\r\n"
		f"Content-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
		"Content-Type: application/octet-stream\r\n\r\n"
	).encode ("utf-8") + content + f"\r\n--{BOUNDARY}--\r\n".encode ("utf-8")

def _multipart_parts (n_files: int, n_values: int) -> bytes:
	parts = [
		f"--{BOUNDARY}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{index}.txt\"\r\n"
		"Content-Type: text/plain\r\n\r\nfile\r\n" for index in range (n_files)
	] + [
		f"--{BOUNDARY}\r\nContent-Disposition: form-data; name=\"value-{index}\"\r\n\r\nvalue\r\n"
		for index in range (n_values)
	]

	return ("".join (parts) + f"--{BOUNDARY}--\r\n").encode ("utf-8")

class TestResponses:

	def test_json_with_accents_is_complete (self, server):
		response = e2e_request ("GET", "/api/e2e/json")

		assert response.status == 200
		assert int (response.headers["content-length"]) == len (response.body)
		assert json.loads (response.body) == {"text": UNICODE_TEXT}

	def test_text_with_accents_is_complete (self, server):
		raw = e2e_raw (b"GET /api/e2e/text HTTP/1.1\r\nHost: localhost\r\n\r\n")

		head, body = raw.split (b"\r\n\r\n", 1)
		length = int ([line for line in head.split (b"\r\n") if line.lower ().startswith (b"content-length")][0].split (b":")[1])

		assert length == len (UNICODE_TEXT.encode ("utf-8"))
		assert body == UNICODE_TEXT.encode ("utf-8")

	def test_response_without_body (self, server):
		response = e2e_request ("GET", "/api/e2e/empty")

		assert response.status == 200
		assert response.body == b""

	def test_redirect_location_is_the_url (self, server):
		response = e2e_request ("GET", "/api/e2e/redirect")

		assert response.status == 303
		assert response.headers["location"] == REDIRECT_LOCATION
		assert b"&amp;" in response.body

	def test_redirect_with_a_long_location (self, server):
		response = e2e_request ("GET", "/api/e2e/redirect/long")

		assert response.status == 303
		assert response.headers["location"] == f"/{LONG_VALUE}"

	@pytest.mark.parametrize ("location", ["huge", "nul"])
	def test_redirect_is_never_sent_without_its_location (self, server, location):
		response = e2e_request ("GET", f"/api/e2e/redirect/{location}")

		assert response.status == 500
		assert "location" not in response.headers

	def test_handler_that_raises_is_answered_with_500 (self, server):
		response = e2e_request ("GET", "/api/e2e/raise")

		assert response.status == 500
		assert response.headers["connection"] == "close"
		assert json.loads (response.body) == {"error": "Internal error!"}

		# the server keeps serving
		assert e2e_request ("GET", "/api/e2e/json").status == 200

	def test_repeated_headers_arrive_in_their_order (self, server):
		raw = e2e_raw (b"GET /api/e2e/cookies HTTP/1.1\r\nHost: localhost\r\n\r\n")

		head, body = raw.split (b"\r\n\r\n", 1)
		lines = head.split (b"\r\n")

		assert lines[0].startswith (b"HTTP/1.1 200")
		assert body == b"cookies"

		# a header can be repeated and it can have any name (cerver 2.1b-11)
		first = lines.index (b"Set-Cookie: session=first; Path=/")
		trace = lines.index (b"X-Trace: abc-123")
		second = lines.index (b"Set-Cookie: theme=dark; Path=/")
		assert first < trace < second
		assert len ([line for line in lines if line.startswith (b"Set-Cookie: ")]) == 2

		# cerver says once that it closes the connection, after the headers of the response
		connection = [line for line in lines if line.lower ().startswith (b"connection:")]
		assert connection == [b"Connection: close"]
		assert lines.index (b"Connection: close") > second

# the bindings of cerver 2.1b-29
class TestVideo:

	def test_whole_video_with_its_content_type (self, server):
		response = e2e_request ("GET", "/api/e2e/video")

		assert response.status == 200
		assert response.headers["content-type"].startswith ("video/x-matroska")
		assert response.body == VIDEO_CONTENT

	def test_range_without_an_end_sends_the_chunk_size (self, server):
		response = e2e_request ("GET", "/api/e2e/video", headers={"Range": "bytes=8-"})

		assert response.status == 206
		assert response.headers["content-range"] == f"bytes 8-{8 + VIDEO_CHUNK_SIZE - 1}/{len (VIDEO_CONTENT)}"
		assert response.body == VIDEO_CONTENT[8:8 + VIDEO_CHUNK_SIZE]

	def test_range_with_an_end_is_not_cut (self, server):
		response = e2e_request ("GET", "/api/e2e/video", headers={"Range": "bytes=0-31"})

		assert response.status == 206
		assert response.body == VIDEO_CONTENT[:32]

	# cerver 2.1b-37: it only gets the header of the whole video
	def test_head_of_a_range (self, server):
		response = e2e_request ("HEAD", "/api/e2e/video", headers={"Range": "bytes=0-31"})

		assert response.status == 200
		assert response.headers["content-length"] == str (len (VIDEO_CONTENT))
		assert response.body == b""

	# cerver 2.1b-37: nothing is sent for a path that is not a regular file, so cerver answers
	@pytest.mark.parametrize ("path", ["file", "video"])
	def test_path_that_is_a_directory (self, server, path):
		assert e2e_request ("GET", f"/api/e2e/directory/{path}").status == 500

class TestWhitelistOfCerver:

	def test_origin_in_the_whitelist (self, server):
		response = e2e_request ("GET", "/api/e2e/whitelist", headers={"Origin": ALLOWED_ORIGIN})

		assert response.status == 200
		assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN

	def test_origin_that_is_not_in_the_whitelist (self, server):
		response = e2e_request ("GET", "/api/e2e/whitelist", headers={"Origin": UNKNOWN_ORIGIN})

		assert response.status == 200
		assert "access-control-allow-origin" not in response.headers

class TestRoutes:

	def test_typed_param (self, server):
		response = e2e_request ("GET", f"/api/e2e/items/{OBJECTID}")

		assert response.status == 200
		assert json.loads (response.body) == {"id": OBJECTID}

	def test_param_that_is_not_its_type (self, server):
		assert e2e_request ("GET", "/api/e2e/items/not-an-objectid").status == 404

	def test_unknown_route (self, server):
		assert e2e_request ("GET", "/api/e2e/unknown").status == 404

	def test_method_not_allowed (self, server):
		response = e2e_request ("GET", "/api/e2e/method")

		assert response.status == 405
		assert "POST" in response.headers["allow"]

	def test_middleware_stops_the_request (self, server):
		response = e2e_request ("GET", "/api/e2e/json", headers={"Content-Type": "X-Block"})

		assert response.status == 403
		assert json.loads (response.body) == {"error": "blocked"}

class TestBody:

	def test_object (self, server):
		body = {"name": UNICODE_TEXT, "count": 2}
		response = e2e_request ("POST", "/api/e2e/body", json.dumps (body).encode ("utf-8"), {"Content-Type": "application/json"})

		assert response.status == 200
		assert json.loads (response.body) == body

	def test_without_body (self, server):
		assert e2e_request ("POST", "/api/e2e/body").status == 400

	@pytest.mark.parametrize ("content", [b"{", b"[1]", b"\xff\xfe"])
	def test_body_that_is_not_an_object (self, server, content):
		assert e2e_request ("POST", "/api/e2e/body", content, {"Content-Type": "application/json"}).status == 400

	def test_body_with_thousands_of_levels (self, server):
		content = b"[" * 100000

		assert e2e_request ("POST", "/api/e2e/body", content, {"Content-Type": "application/json"}).status == 400

		# the server still answers
		assert e2e_request ("POST", "/api/e2e/body", b"{}", {"Content-Type": "application/json"}).status == 200

class TestParser:

	def test_query_with_a_body (self, server):
		body = {"select": ["name"]}
		response = e2e_request ("QUERY", "/api/e2e/query", json.dumps (body).encode ("utf-8"), {"Content-Type": "application/json"})

		assert response.status == 200
		assert json.loads (response.body) == {"query": body}

	@pytest.mark.parametrize ("request_bytes", [
		b"GET /api/e2e/json HTTP/1.1\nHost: localhost\n\n",
		b"GET /api/e2e/json HTTP/3.0\r\nHost: localhost\r\n\r\n",
		b"GET /api/e2e/json HTTP/1.1\r\nHost: localhost\r\nX-Folded: a\r\n b\r\n\r\n",
		b"DESCRIBE /api/e2e/json HTTP/1.1\r\nHost: localhost\r\n\r\n"
	])
	def test_strict_mode (self, server, request_bytes):
		assert e2e_raw (request_bytes).startswith (b"HTTP/1.1 400")

	# since cerver 2.1b-25 a minor version above 1 is served as HTTP/1.1 (RFC 9112 section 2.3), it was a 400
	def test_a_higher_minor_version_is_served_as_1_1 (self, server):
		response = e2e_raw (b"GET /api/e2e/json HTTP/1.5\r\nHost: localhost\r\n\r\n")

		assert response.startswith (b"HTTP/1.1 200")
		assert json.loads (response.split (b"\r\n\r\n", 1)[1]) == {"text": UNICODE_TEXT}

class TestUpload:

	def test_file (self, server):
		response = e2e_request (
			"POST", "/api/e2e/upload", _multipart ("photo.jpg", b"content"),
			{"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}
		)

		assert response.status == 200

		files = json.loads (response.body)["files"]
		assert len (files) == 1
		assert files[0]["original"] == "photo.jpg"
		assert files[0]["client"] == "photo.jpg"
		assert files[0]["saved"]

	# cerver 2.0b-82: the filename as the client sent it is kept, and a long one is not cut
	def test_file_with_the_filename_of_the_client (self, server):
		filename = "analcohólicos final " + ("f" * LONG_FILENAME_SIZE) + ".txt"
		response = e2e_request (
			"POST", "/api/e2e/upload", _multipart (filename, b"content"),
			{"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}
		)

		assert response.status == 200

		files = json.loads (response.body)["files"]
		assert len (files) == 1
		assert files[0]["client"] == filename
		assert files[0]["original"] == "analcohlicosfinal" + ("f" * LONG_FILENAME_SIZE) + ".txt"
		assert files[0]["saved"].endswith (".txt")
		assert len (os.path.basename (files[0]["saved"])) <= HTTP_MULTI_PART_SAVED_NAME_MAX_SIZE

	def test_file_input_without_file (self, server):
		response = e2e_request (
			"POST", "/api/e2e/upload", _multipart ("", b""),
			{"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}
		)

		assert response.status == 200

	# cerver 2.1b-37: the parts of a request are counted with an unsigned int
	@pytest.mark.parametrize ("n_files, n_values", [
		(1, 2), (255, 0), (256, 0), (257, 0), (0, 255), (0, 256), (0, 257), (300, 400)
	])
	def test_count_of_the_parts (self, server, n_files, n_values):
		response = e2e_request (
			"POST", "/api/e2e/upload/count", _multipart_parts (n_files, n_values),
			{"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}
		)

		assert response.status == 200
		assert json.loads (response.body) == {"files": n_files, "values": n_values}

	# cerver 2.1b-37: a multi-part request needs the modifier, also a form without files
	@pytest.mark.parametrize ("n_files, n_values", [(1, 0), (0, 1)])
	def test_endpoint_without_the_modifier (self, server, n_files, n_values):
		response = e2e_request (
			"POST", "/api/e2e/upload/undeclared", _multipart_parts (n_files, n_values),
			{"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}
		)

		assert response.status == 415

	def test_endpoint_with_the_modifier_of_its_group (self, server):
		response = e2e_request (
			"POST", "/api/forms/inherited", _multipart_parts (0, 2),
			{"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}
		)

		assert response.status == 200
		assert json.loads (response.body) == {"values": 2}

	# cerver 2.1b-37: a body that is cut before its last boundary is not handled
	def test_body_without_its_last_boundary (self, server):
		body = _multipart_parts (1, 1).replace (f"--{BOUNDARY}--\r\n".encode ("utf-8"), b"")

		response = e2e_request (
			"POST", "/api/e2e/upload/count", body,
			{"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}
		)

		assert response.status == 400

class TestContentType:

	# cerver 2.1b-37: the type is compared without case and without its parameters
	@pytest.mark.parametrize ("content_type, is_json", [
		("application/json", True), ("application/json; charset=utf-8", True), ("Application/JSON", True),
		("application/jsonl", False), ("text/plain", False)
	])
	def test_json (self, server, content_type, is_json):
		response = e2e_request ("POST", "/api/e2e/type", b"{}", {"Content-Type": content_type})

		assert response.status == 200
		assert json.loads (response.body) == {"json": is_json}

def _gone_found () -> dict:
	return json.loads (e2e_request ("GET", "/api/e2e/gone/found").body)

def _gone_leave (reset: bool) -> dict:
	"""Leaves while the python handler waits, returns what the handler found."""
	before = len (_gone_found ()["states"])

	connection = socket.create_connection ((SERVER_ADDRESS, SERVER_PORT))
	connection.sendall (GONE_REQUEST)
	time.sleep (GONE_START_SECONDS)

	if (reset):
		connection.setsockopt (socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)

	connection.close ()

	deadline = time.monotonic () + GONE_WAIT_SECONDS
	found = _gone_found ()
	while ((len (found["states"]) == before) and (time.monotonic () < deadline)):
		time.sleep (GONE_POLL_SECONDS)
		found = _gone_found ()

	return {"state": found["states"][before], "gone": found["gone"][before]}

class TestClientGone:

	def test_handler_finds_its_client_closed (self, server):
		assert _gone_leave (False) == {"state": "Closed", "gone": True}

	def test_handler_finds_its_client_reset (self, server):
		assert _gone_leave (True) == {"state": "Reset", "gone": True}
