"""The streamed responses: the status and the headers, then the body in pieces."""

import csv
import io
import os
import re
import time
import unicodedata
import urllib.parse
import zipfile

from ctypes import c_void_p, c_size_t, c_uint8, c_bool
from typing import Any, Iterable, Iterator

from ...lib import lib_c_string, lib_function
from ...utils.log import cerver_log_error

from ..cerver.receive import http_receive_get_endpoint, http_receive_is_head
from ..content import HTTP_CONTENT_TYPE_BIN, HTTP_CONTENT_TYPE_CSV, HTTP_CONTENT_TYPE_ZIP
from ..requests.methods import REQUEST_METHOD_HEAD
from ..status import HTTP_STATUS_OK
from ..tree import http_endpoint_get_method

from .core import http_response_add_content_type_header
from .core import http_response_create, http_response_delete
from .core import http_response_fields, http_response_fields_add, http_response_fields_have

__all__ = [
	"http_response_stream_begin", "http_response_stream_write",
	"http_response_stream_end", "http_response_stream_end_with_trailers",
	"http_response_stream_abort", "http_response_stream_is_active",
	"http_content_disposition",
	"http_response_stream_send", "http_response_csv_send", "http_response_zip_send"
]

# the small pieces are joined until they have this size, to not make a send for each one
STREAM_BUFFER_SIZE = 1 << 14

# how much of a file is read at once
STREAM_FILE_SIZE = 1 << 16

TEXT_ENCODING = "utf-8"

CONTENT_TYPE_NAME = b"Content-Type"

CSV_BOM = b"\xef\xbb\xbf"

# a cell that starts with one of them can run as a formula when the file is opened, unless it is a number
CSV_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")
CSV_FORMULA_ESCAPE = "'"
CSV_NUMBER_PATTERN = re.compile (r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?")

# the characters that the filename of a header can not have between quotes
FILENAME_INVALID_PATTERN = re.compile (r"[^\x20-\x7e]|[\"\\%]")
FILENAME_REPLACEMENT = "_"

DISPOSITION_NAME = "Content-Disposition"
DISPOSITION_FIELD = b"content-disposition"

ZIP_PARENT = ".."
ZIP_DRIVE_PATTERN = re.compile (r"[A-Za-z]:")

http_response_stream_begin = lib_function (
	"http_response_stream_begin", [c_void_p, c_void_p], c_uint8,
	"""Sends the status and the headers of a response without Content-Length.

	The body is chunked to an HTTP/1.1 client, and it ends when the connection closes for an
	HTTP/1.0 one. Cerver ends a stream that its handler did not end.

	Args:
		http_receive: The HttpReceive of the request.
		response: The HttpResponse with the status and the headers.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_stream_write = lib_function (
	"http_response_stream_write", [c_void_p, c_void_p, c_size_t], c_uint8,
	"""Sends a piece of the body of a stream.

	Args:
		http_receive: The HttpReceive of the request.
		data: The bytes of the piece.
		length: Their length.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_stream_end = lib_function (
	"http_response_stream_end", [c_void_p], c_uint8,
	"""Ends a stream.

	Args:
		http_receive: The HttpReceive of the request.

	Returns:
		0 on success, 1 on error.
	"""
)

http_response_stream_end_with_trailers = lib_function (
	"http_response_stream_end_with_trailers", [c_void_p, c_void_p], c_uint8,
	"""Ends a stream with trailers, the headers that are only known after the body was sent (since cerver 2.1b-26).

	In HTTP/1.1 the trailers follow the last chunk (RFC 9112 section 7.1.2), and in HTTP/2 they are the header
	block that ends the stream (RFC 9113 section 8.1). The response that began the stream should name them in its
	Trailer header. They are not sent to a client of HTTP/1.0, whose stream is not chunked, nor in the response of
	a HEAD request.

	Args:
		http_receive: The HttpReceive of the request.
		trailers: An HttpResponse whose headers are the trailers (http_response_header_add (),
			http_response_header_add_with_name ()); only its headers are read and it stays with its owner. None, or
			one without headers, ends the stream like http_response_stream_end ().

	Returns:
		0 when the stream was ended or it was already ended, 1 for a NULL receive, a stream that was not begun or
		that failed, or an end that was not sent.
	"""
)

http_response_stream_abort = lib_function (
	"http_response_stream_abort", [c_void_p], c_uint8,
	"""Ends the connection without the end of the body, so the client knows that it is not complete (since cerver 2.1b-40).

	A handler calls it when it can not produce the rest of a body: without it cerver ends the stream, and the client
	takes a cut body as a complete one. The connection ends when the handler returns. The one of an HTTP/1.0 client is
	reset, and what it did not receive yet is lost. In HTTP/2 only the stream ends, with a RST_STREAM.

	Args:
		http_receive: The HttpReceive of the request.

	Returns:
		0 when it was aborted or it had already failed, and for a HEAD request; 1 for a stream that was not begun or
		that already ended.
	"""
)

http_response_stream_is_active = lib_function (
	"http_response_stream_is_active", [c_void_p], c_bool,
	"""Returns if a stream was begun and not ended.

	Args:
		http_receive: The HttpReceive of the request.

	Returns:
		True while it is active.
	"""
)

def http_content_disposition (filename: str) -> str:
	"""Returns the Content-Disposition of a download, with its name in ASCII and in utf-8 (RFC 6266 and RFC 8187).

	Args:
		filename: The name of the file, with any character.

	Returns:
		The value of the header.
	"""
	ascii_name = unicodedata.normalize ("NFKD", filename)
	ascii_name = "".join (character for character in ascii_name if (not unicodedata.combining (character)))
	ascii_name = FILENAME_INVALID_PATTERN.sub (FILENAME_REPLACEMENT, ascii_name)

	return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{urllib.parse.quote (filename, safe='')}"

def http_response_download_headers (filename: str, headers: dict | None) -> dict:
	"""Returns the headers of a download with its Content-Disposition."""
	result = {name: value for name, value in (headers or {}).items () if (lib_c_string (name).lower () != DISPOSITION_FIELD)}
	result[DISPOSITION_NAME] = http_content_disposition (filename)

	return result

def stream_close (iterator: Any, source: Any) -> None:
	"""Closes an iterator, so the finally blocks of a generator run now, and what it came from when it is another object."""
	try:
		if (hasattr (iterator, "close")):
			iterator.close ()

	finally:
		if ((source is not iterator) and hasattr (source, "close")):
			source.close ()

def stream_begin (http_receive: int, status: int, content_type: int, fields: list) -> bool:
	"""Sends the headers of a stream, returns False if they were not sent."""
	response = http_response_create (status, None, 0)
	if (not response):
		raise RuntimeError ("The response could not be created")

	try:
		if (not http_response_fields_have (fields, CONTENT_TYPE_NAME)):
			http_response_add_content_type_header (response, content_type)

		http_response_fields_add (response, fields, is_new=True)

		return http_response_stream_begin (http_receive, response) == 0

	finally:
		http_response_delete (response)

def stream_is_head (http_receive: int) -> bool:
	"""Returns if a request is a HEAD one, by the GET route of its path or by a HEAD route."""
	endpoint = http_receive_get_endpoint (http_receive)

	return http_receive_is_head (http_receive) or (bool (endpoint) and (http_endpoint_get_method (endpoint) == REQUEST_METHOD_HEAD))

def stream_joined (pieces: Iterator [bytes]) -> Iterator [bytes]:
	"""Joins the small pieces of a body until they have the size of a send."""
	joined = bytearray ()

	for piece in pieces:
		joined += piece
		if (len (joined) >= STREAM_BUFFER_SIZE):
			yield bytes (joined)
			joined.clear ()

	if (joined):
		yield bytes (joined)

def http_response_stream_send (
	http_receive: int, pieces: Iterable [bytes],
	status: int = HTTP_STATUS_OK, content_type: int = HTTP_CONTENT_TYPE_BIN, headers: dict | None = None
) -> bool:
	"""Sends the pieces of a body as they are produced, joining the small ones.

	The first bytes are produced before the headers are sent, so an error there can still be answered with its own
	status. An error after them is raised too, but the client already has a 200: the connection ends without the end of
	the body (http_response_stream_abort ()), so the client knows that it is not complete. The one of an HTTP/1.0 client
	is reset, and it can lose bytes that were already sent; in HTTP/2 only the stream is reset. The log says it.

	The headers are sent with the first 16 KiB of the body, or at its end if it is smaller. The request keeps its thread
	until the end. The pieces of a HEAD request to a route are not produced; the ones of the catch all handler are,
	and nothing of them is sent.

	Args:
		http_receive: The HttpReceive of the request.
		pieces: The bytes of the body, usually a generator. It is always closed, so the finally blocks of one that started run;
			Python does not run any code of a generator that never started, like the one of a HEAD request.
		status: An HTTP_STATUS_* value.
		content_type: An HTTP_CONTENT_TYPE_* value, a Content-Type in the headers replaces it.
		headers: More headers by their name, see http_response_fields ().

	Returns:
		True when everything was sent, False if the client left before the end.

	Raises:
		ValueError: If a header can not be sent.
	"""
	iterator = iter (pieces)
	begun = False

	try:
		fields = http_response_fields (headers)

		if (stream_is_head (http_receive)):
			return stream_begin (http_receive, status, content_type, fields)

		joined = stream_joined (iterator)
		piece = next (joined, b"")

		sent = begun = stream_begin (http_receive, status, content_type, fields)
		while (sent and piece):
			sent = http_response_stream_write (http_receive, piece, len (piece)) == 0
			if (sent):
				piece = next (joined, b"")

		return sent and (http_response_stream_end (http_receive) == 0)

	except BaseException:
		if (begun):
			http_response_stream_abort (http_receive)
			cerver_log_error ("A stream failed after its first bytes, its client got an incomplete body")

		raise

	finally:
		stream_close (iterator, pieces)

def csv_cell (value: Any) -> Any:
	"""Returns the value of a cell that can not run as a formula."""
	result = value

	# csv writes the text of any other object
	if ((value is not None) and (not isinstance (value, (int, float)))):
		text = str (value)
		if (text.startswith (CSV_FORMULA_STARTS) and (not CSV_NUMBER_PATTERN.fullmatch (text))):
			result = CSV_FORMULA_ESCAPE + text

	return result

def csv_pieces (rows: Iterable [Iterable], bom: bool, escape_formulas: bool) -> Iterator [bytes]:
	"""Encodes each row of a CSV, the BOM goes with the first one."""
	text = io.StringIO (newline="")
	writer = csv.writer (text)

	prefix = CSV_BOM if (bom) else b""

	for row in rows:
		writer.writerow ([csv_cell (value) for value in row] if (escape_formulas) else row)

		yield prefix + text.getvalue ().encode (TEXT_ENCODING)

		prefix = b""
		text.seek (0)
		text.truncate ()

	if (prefix):
		yield prefix

def http_response_csv_send (
	http_receive: int, rows: Iterable [Iterable], filename: str,
	bom: bool = False, escape_formulas: bool = True, headers: dict | None = None
) -> bool:
	"""Sends a CSV as its rows are produced, as a download; see http_response_stream_send ().

	Args:
		http_receive: The HttpReceive of the request.
		rows: The rows, each one with its values; the first one can have the names of the columns. They are always closed
			if they have a close (), like a cursor.
		filename: The name of the file.
		bom: True to start with the BOM of utf-8, that Excel needs to show the accents.
		escape_formulas: True to add an apostrophe before the texts that a spreadsheet would run as a formula: the ones
			that start with =, +, - or @ and are not a number. It looks at the start of each cell, so it does not cover a
			spreadsheet that is set to separate them with another character than the comma.
		headers: More headers by their name.

	Returns:
		True when everything was sent, False if the client left before the end.
	"""
	iterator = iter (rows)

	try:
		return http_response_stream_send (
			http_receive, csv_pieces (iterator, bom, escape_formulas),
			content_type=HTTP_CONTENT_TYPE_CSV, headers=http_response_download_headers (filename, headers)
		)

	finally:
		stream_close (iterator, rows)

class ZipOutput:
	"""A file that is only written: it keeps the bytes of a ZIP until they are sent."""

	def __init__ (self):
		self.content = bytearray ()

	def write (self, data: Any) -> int:
		"""Adds bytes."""
		self.content += data
		return len (data)

	def flush (self) -> None:
		"""Does nothing, zipfile calls it."""

	def take (self) -> bytes:
		"""Returns the bytes that were written since the last call."""
		result = bytes (self.content)
		self.content.clear ()

		return result

def zip_name_check (name: str) -> None:
	"""Checks the name of a file of a ZIP.

	Raises:
		ValueError: If it is empty, or if it would be extracted out of its folder.
	"""
	path = name.replace ("\\", "/")

	if ((not path) or path.startswith ("/") or ZIP_DRIVE_PATTERN.match (path) or (ZIP_PARENT in path.split ("/"))):
		raise ValueError (f"Invalid name in a ZIP: {name!r}")

def zip_entry (name: str, source: str | os.PathLike | bytes, compression: int) -> tuple:
	"""Returns the ZipInfo of a file and the file to read it."""
	zip_name_check (name)

	if (isinstance (source, bytes)):
		info = zipfile.ZipInfo (name, time.localtime ()[:6])
		info.file_size = len (source)
		content = io.BytesIO (source)

	else:
		info = zipfile.ZipInfo.from_file (source, name, strict_timestamps=False)
		content = open (source, "rb")

	info.compress_type = compression

	return info, content

def zip_pieces (files: Iterable [tuple], compression: int) -> Iterator [bytes]:
	"""Encodes the files of a ZIP, and its directory at the end."""
	output = ZipOutput ()
	archive = zipfile.ZipFile (output, "w", compression)

	for name, source in files:
		info, content = zip_entry (name, source, compression)

		with content, archive.open (info, "w") as entry:
			data = content.read (STREAM_FILE_SIZE)
			while (data):
				entry.write (data)
				yield output.take ()
				data = content.read (STREAM_FILE_SIZE)

	archive.close ()
	yield output.take ()

def http_response_zip_send (
	http_receive: int, files: Iterable [tuple], filename: str,
	compression: int = zipfile.ZIP_STORED, headers: dict | None = None
) -> bool:
	"""Sends a ZIP as its files are read, as a download; see http_response_stream_send ().

	Args:
		http_receive: The HttpReceive of the request.
		files: The (name in the ZIP, source) of each file, where the source is its path or its bytes. A name that is
			absolute or that has .. is a ValueError. A repeated name is in the ZIP twice, but most programs extract only
			its last file, so they have to be different. It is always closed if it has a close ().
		filename: The name of the ZIP.
		compression: A ZIP_* value of zipfile, without compression by default because the images already have it.
		headers: More headers by their name.

	Returns:
		True when everything was sent, False if the client left before the end.
	"""
	iterator = iter (files)

	try:
		return http_response_stream_send (
			http_receive, zip_pieces (iterator, compression),
			content_type=HTTP_CONTENT_TYPE_ZIP, headers=http_response_download_headers (filename, headers)
		)

	finally:
		stream_close (iterator, files)
