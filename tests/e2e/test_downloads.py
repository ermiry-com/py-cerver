"""The downloads that are sent as they are produced: streams, CSVs and ZIPs."""

import csv
import http.client
import io
import os
import pytest
import socket
import struct
import threading
import zipfile

from decimal import Decimal
from pathlib import Path

from cerver import cerver_set_handler_type
from cerver.http import HTTP_CONTENT_TYPE_TXT
from cerver.http import HTTP_STATUS_ACCEPTED
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_response_csv_send
from cerver.http import http_response_stream_send
from cerver.http import http_response_zip_send
from cerver.testing import HttpTestClient

from handler import handler_type
from handler import keep_alive_configure

pytestmark = [pytest.mark.e2e]

WAIT_SECONDS = 8

PIECES = [f"piece {index} ".encode ("utf-8") for index in range (1 << 12)]
BIG_PIECE = b"x" * (1 << 20)

ROWS = [["name", "value"], ["ñandú, \"quoted\"", 1.5], ["two\nlines", None]]
FORMULAS = [Path ("=1+1"), "+1+1", "-1+cmd", "@SUM(A1)", "\t=1", "\uff1d1", "-1.5", "+5215512345678", "-1e5", "-.5", Decimal ("-1E+2"), -2, "a=b", ""]
ESCAPED = ["'=1+1", "'+1+1", "'-1+cmd", "'@SUM(A1)", "'\t=1", "'\uff1d1", "-1.5", "+5215512345678", "-1e5", "-.5", "-1E+2", "-2", "a=b", ""]

MANY_ROWS = 100_000
# the body has about 10 MB
MANY_ROWS_TEXT = "x" * 100
MEMORY_KILOBYTES = 4 * 1024

FILENAME = "visitas de añejo \"1\".csv"

LINGER_RESET = struct.pack ("ii", 1, 0)

produced = []
closed = threading.Event ()
sent = []

class Running:
	"""The handlers that did not return yet: a client has all the response before its handler returns."""

	def __init__ (self):
		self.condition = threading.Condition ()
		self.n_handlers = 0

	def __enter__ (self):
		with self.condition:
			self.n_handlers += 1

	def __exit__ (self, *error):
		with self.condition:
			self.n_handlers -= 1
			self.condition.notify_all ()

	def wait (self) -> bool:
		"""Waits until they return, returns False if they did not."""
		with self.condition:
			return self.condition.wait_for (lambda: self.n_handlers == 0, WAIT_SECONDS)

running = Running ()

def pieces_record (pieces):
	"""A generator that tells when it was closed."""
	try:
		for piece in pieces:
			produced.append (len (piece))
			yield piece

	finally:
		closed.set ()

class Source:
	"""An iterator with a close (), like the cursor of a query."""

	def __init__ (self, values):
		self.values = iter (values)

	def __iter__ (self):
		return self

	def __next__ (self):
		return next (self.values)

	def close (self):
		closed.set ()

class Result (Source):
	"""A result with a close () that is not its own iterator, like the one of some drivers."""

	def __iter__ (self):
		return iter ([*self.values])

def memory (name: str) -> int:
	"""Reads a value of the memory of the process, in kilobytes."""
	with open ("/proc/self/status") as status:
		return next (int (line.split ()[1]) for line in status if (line.startswith (name)))

def pieces_fail (n_pieces: int):
	for _ in range (n_pieces):
		yield BIG_PIECE

	raise RuntimeError ("the query failed")

def pieces_forever ():
	while (True):
		yield BIG_PIECE

def create_service (port: int) -> int:
	service = http_cerver_configuration ("downloads", port=port, n_threads=4)
	cerver_set_handler_type (service, handler_type ())
	keep_alive_configure (http_cerver_get (service))
	api = http_group (http_cerver_get (service), "api")

	def stream (name, pieces, **options):
		@api.get (f"/{name}")
		@http_json
		def handler (http_receive, request):
			with running:
				sent.append (http_response_stream_send (http_receive, pieces_record (pieces ()), **options))

	@api.head ("/only-head")
	@http_json
	def only_head (http_receive, request):
		with running:
			sent.append (http_response_stream_send (http_receive, pieces_record (pieces_forever ())))

	@api.get ("/source")
	@http_json
	def source (http_receive, request):
		http_response_csv_send (http_receive, Source (ROWS), "rows.csv")

	@api.get ("/result")
	@http_json
	def result (http_receive, request):
		http_response_csv_send (http_receive, Result (ROWS), "rows.csv")

	@api.get ("/result-zip")
	@http_json
	def result_zip (http_receive, request):
		http_response_zip_send (http_receive, Result ([("a", b"content")]), "a.zip")

	@api.get ("/result-stream")
	@http_json
	def result_stream (http_receive, request):
		http_response_stream_send (http_receive, Result (PIECES))

	@api.get ("/source-header")
	@http_json
	def source_header (http_receive, request):
		http_response_csv_send (http_receive, Source (ROWS), "rows.csv", headers={"X Unknown": "value"})

	@api.get ("/source-zip")
	@http_json
	def source_zip (http_receive, request):
		http_response_zip_send (http_receive, Source ([("a", b"content")]), "a.zip", headers={"content-disposition": "inline"})

	stream ("pieces", lambda: PIECES, content_type=HTTP_CONTENT_TYPE_TXT, status=HTTP_STATUS_ACCEPTED, headers={"Age": 1})
	stream ("big", lambda: [BIG_PIECE] * 4)
	stream ("empty", lambda: [])
	stream ("fail-first", lambda: pieces_fail (0))
	stream ("fail-later", lambda: pieces_fail (2))
	stream ("forever", pieces_forever)
	stream ("header", lambda: PIECES, headers={"X Unknown": "value"})
	stream ("text", lambda: ["a str"])

	@api.get ("/rows")
	def rows (http_receive, request):
		http_response_csv_send (http_receive, pieces_record (ROWS), FILENAME)

	@api.get ("/rows-bom")
	def rows_bom (http_receive, request):
		http_response_csv_send (http_receive, ROWS, "rows.csv", bom=True)

	@api.get ("/rows-bom-empty")
	def rows_bom_empty (http_receive, request):
		http_response_csv_send (http_receive, [], "rows.csv", bom=True)

	@api.get ("/rows-bom-fail")
	@http_json
	def rows_bom_fail (http_receive, request):
		http_response_csv_send (http_receive, pieces_fail (0), "rows.csv", bom=True)

	@api.get ("/formulas")
	def formulas (http_receive, request):
		http_response_csv_send (http_receive, [FORMULAS], "formulas.csv")

	@api.get ("/formulas-raw")
	def formulas_raw (http_receive, request):
		http_response_csv_send (http_receive, [FORMULAS], "formulas.csv", escape_formulas=False)

	@api.get ("/many")
	def many (http_receive, request):
		http_response_csv_send (http_receive, ([index, MANY_ROWS_TEXT] for index in range (MANY_ROWS)), "many.csv")

	@api.get ("/zip")
	def zip_files (http_receive, request):
		http_response_zip_send (
			http_receive, pieces_record ([("código/test.py", __file__), ("big.bin", BIG_PIECE), ("empty", b"")]), "fotos.zip"
		)

	@api.get ("/zip-deflated")
	def zip_deflated (http_receive, request):
		http_response_zip_send (http_receive, [("big.bin", BIG_PIECE)], "big.zip", compression=zipfile.ZIP_DEFLATED)

	for index, name in enumerate (["../a", "/a", "a/../b", "..\\a", "C:\\a", ""]):
		@api.get (f"/zip-name-{index}")
		@http_json
		def zip_name (http_receive, request, name=name):
			http_response_zip_send (http_receive, [(name, b"content")], "bad.zip")

	@api.get ("/zip-missing")
	@http_json
	def zip_missing (http_receive, request):
		http_response_zip_send (http_receive, [("a", "/missing/file")], "bad.zip")

	return service

@pytest.fixture (scope="module")
def client ():
	with HttpTestClient (create_service, timeout=WAIT_SECONDS) as test_client:
		yield test_client

@pytest.fixture (autouse=True)
def records ():
	assert running.wait ()
	produced.clear ()
	sent.clear ()
	closed.clear ()

class TestStream:

	def test_the_body_is_the_same (self, client):
		response = client.get ("/api/pieces")

		assert response.status == 202
		assert response.body == b"".join (PIECES)
		assert response.headers["Transfer-Encoding"] == "chunked"
		assert response.headers["Age"] == "1"
		assert closed.is_set ()

		assert client.get ("/api/big").body == BIG_PIECE * 4

	def test_an_empty_body (self, client):
		response = client.get ("/api/empty")

		assert response.status == 200
		assert response.body == b""

	def test_head_does_not_produce_the_body (self, client):
		response = client.head ("/api/big")

		assert response.status == 200
		assert response.body == b""
		assert produced == []

	def test_a_head_route_does_not_produce_the_body (self, client):
		assert client.head ("/api/only-head").status == 200
		assert produced == []

		assert running.wait ()
		assert sent == [True]

	def test_an_error_after_the_headers_in_http_1_0 (self, client):
		with socket.create_connection (("127.0.0.1", client.port), timeout=WAIT_SECONDS) as connection:
			connection.sendall (b"GET /api/fail-later HTTP/1.0\r\n\r\n")

			# the end of the connection would be the end of the body, so it is reset
			with pytest.raises (ConnectionResetError):
				while (connection.recv (1 << 16)):
					pass

		assert closed.wait (WAIT_SECONDS)

	@pytest.mark.parametrize ("name", ["fail-first", "header", "text"])
	def test_an_error_before_the_headers_is_a_500 (self, client, name):
		response = client.get (f"/api/{name}")

		assert response.status == 500
		assert response.json () == {"error": "Internal error!"}

	def test_an_error_after_the_headers (self, client):
		with pytest.raises (http.client.IncompleteRead) as raised:
			client.get ("/api/fail-later")

		# the client gets what was produced, and knows that it is not everything
		assert raised.value.partial == BIG_PIECE * 2
		assert closed.is_set ()
		assert sent == []

	def test_a_client_that_leaves (self, client):
		with socket.create_connection (("127.0.0.1", client.port), timeout=WAIT_SECONDS) as connection:
			connection.sendall (b"GET /api/forever HTTP/1.1\r\nHost: localhost\r\n\r\n")
			assert connection.recv (1 << 10).startswith (b"HTTP/1.1 200")
			connection.setsockopt (socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)

		assert closed.wait (WAIT_SECONDS)
		assert running.wait ()
		assert sent == [False]

		# the next request is only answered by a cerver that goes on
		assert client.get ("/api/empty").status == 200

class TestSources:

	@pytest.mark.parametrize ("method, name, status", [
		("GET", "source", 200), ("HEAD", "source", 200), ("GET", "source-header", 500),
		("GET", "source-zip", 200), ("HEAD", "source-zip", 200), ("GET", "result", 200), ("HEAD", "result", 200),
		("GET", "result-zip", 200), ("HEAD", "result-zip", 200), ("GET", "result-stream", 200)
	])
	def test_it_is_always_closed (self, client, method, name, status):
		assert client.request (method, f"/api/{name}").status == status
		assert closed.wait (WAIT_SECONDS)

	def test_the_disposition_goes_once (self, client):
		assert len (client.get ("/api/source-zip").headers.get_all ("Content-Disposition")) == 1

class TestCsv:

	def test_the_rows_are_the_same (self, client):
		response = client.get ("/api/rows")

		expected = io.StringIO (newline="")
		csv.writer (expected).writerows (ROWS)

		assert response.headers["Content-Type"].startswith ("text/csv")
		assert response.text () == expected.getvalue ()
		assert response.headers["Content-Disposition"] == (
			"attachment; filename=\"visitas de anejo _1_.csv\"; filename*=UTF-8''visitas%20de%20a%C3%B1ejo%20%221%22.csv"
		)
		assert closed.is_set ()

	def test_the_bom_goes_once (self, client):
		assert client.get ("/api/rows-bom").body == b"\xef\xbb\xbf" + client.get ("/api/rows").body
		assert client.get ("/api/rows-bom-empty").body == b"\xef\xbb\xbf"

	def test_an_error_of_the_first_row_is_a_500_with_the_bom (self, client):
		assert client.get ("/api/rows-bom-fail").status == 500

	def test_the_formulas (self, client):
		assert list (csv.reader (io.StringIO (client.get ("/api/formulas").text (), newline=""))) == [ESCAPED]
		assert list (csv.reader (io.StringIO (client.get ("/api/formulas-raw").text (), newline=""))) == [[str (value) for value in FORMULAS]]

	@pytest.mark.slow
	@pytest.mark.skipif ("asan" in os.environ.get ("LD_PRELOAD", ""), reason="the sanitizer keeps the memory that is released")
	def test_the_memory_does_not_grow_with_the_rows (self, client):
		client.get ("/api/rows")
		before = memory ("VmRSS")

		# the peak starts again from the memory of now
		with open ("/proc/self/clear_refs", "w") as clear_refs:
			clear_refs.write ("5")

		# the body is discarded as it arrives, the client is in the same process
		size = 0
		with socket.create_connection (("127.0.0.1", client.port), timeout=WAIT_SECONDS) as connection:
			connection.sendall (b"GET /api/many HTTP/1.1\r\nHost: localhost\r\n\r\n")
			while (piece := connection.recv (1 << 14)):
				size += len (piece)

		assert size > MANY_ROWS * len (MANY_ROWS_TEXT)
		assert (memory ("VmHWM") - before) < MEMORY_KILOBYTES

class TestZip:

	def test_the_files_are_the_same (self, client):
		response = client.get ("/api/zip")

		assert response.headers["Content-Type"] == "application/zip"
		assert closed.is_set ()

		with zipfile.ZipFile (io.BytesIO (response.body)) as archive:
			assert archive.testzip () is None
			assert archive.namelist () == ["código/test.py", "big.bin", "empty"]
			assert archive.read ("código/test.py") == open (__file__, "rb").read ()
			assert archive.read ("big.bin") == BIG_PIECE
			assert archive.getinfo ("big.bin").compress_type == zipfile.ZIP_STORED

	def test_with_compression (self, client):
		response = client.get ("/api/zip-deflated")

		assert len (response.body) < len (BIG_PIECE)
		assert zipfile.ZipFile (io.BytesIO (response.body)).read ("big.bin") == BIG_PIECE

	@pytest.mark.parametrize ("index", range (6))
	def test_a_name_out_of_the_folder (self, client, index):
		assert client.get (f"/api/zip-name-{index}").status == 500

	def test_a_file_that_does_not_exist (self, client):
		assert client.get ("/api/zip-missing").status == 500
