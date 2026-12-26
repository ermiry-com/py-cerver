"""The uploads of a files cerver (e2e/uploads.py), sent with a plain socket: how slow its client can be."""

import cbor2
import os
import pytest
import socket
import time
from pathlib import Path

from cerver.core import PACKET_FLAG_SERIALIZED
from cerver.core import PACKET_TYPE_APP, PACKET_TYPE_REQUEST
from cerver.core import REQUEST_PACKET_TYPE_SEND_FILE
from cerver.core import SERIALIZER_VERSION_KEY

from e2e.conftest import output, start, stop, wait_listening
from e2e.test_protocol import receive_packet, send_packet
from probes import PROBE_FIELD, PROBE_VALUES

pytestmark = [pytest.mark.e2e]

UPLOADS_SCRIPT = Path (__file__).parent / "uploads.py"

UPLOADS_ADDRESS = "127.0.0.1"
UPLOADS_PORT = 8089

WAIT_SECONDS = 8
POLL_SECONDS = 0.05

FILENAME = "upload.txt"

# the version and the keys of the fields of a FileHeader
FILE_HEADER_VERSION = 1
FILE_HEADER_FILENAME = 1
FILE_HEADER_LEN = 2

# a piece each 100 milliseconds, for longer than the 2 seconds that a file waits
PIECES = 40
PIECE_SECONDS = 0.1

# 10 bytes per second, that the default rate cuts, and 4000, that it does not
SLOW_PIECE = b"0"
MEDIUM_PIECE = b"0123456789" * 40

# an upload that is refused ends with its first bytes, and not after some of the time that it has
PIECES_MINIMUM = 10

# with this rate the pieces give almost no time to their client
FAST_RATE = 100000
FAST_DATA = b"x" * (FAST_RATE * 4)

def upload_start (connection: socket.socket, size: int) -> None:
	receive_packet (connection)

	# shortens the timeout of the connection
	send_packet (connection, PACKET_TYPE_APP, 0, b"timeout")

	header = cbor2.dumps ({SERIALIZER_VERSION_KEY: FILE_HEADER_VERSION, FILE_HEADER_FILENAME: FILENAME, FILE_HEADER_LEN: size})
	send_packet (connection, PACKET_TYPE_REQUEST, REQUEST_PACKET_TYPE_SEND_FILE, header, PACKET_FLAG_SERIALIZED)

def upload_pieces (connection: socket.socket, piece: bytes) -> int:
	"""Returns the pieces that were sent before the cerver ended the connection."""
	sent = 0
	try:
		for _ in range (PIECES):
			connection.sendall (piece)
			sent += 1
			time.sleep (PIECE_SECONDS)

	except (BrokenPipeError, ConnectionResetError):
		pass

	return sent

def saved_wait (path: Path, data: bytes) -> bool:
	deadline = time.monotonic () + WAIT_SECONDS
	while (time.monotonic () < deadline):
		if ([(path / name).read_bytes () for name in os.listdir (path)] == [data]):
			return True

		time.sleep (POLL_SECONDS)

	return False

class TestMinReceiveRate:

	@pytest.fixture
	def uploads (self, request, tmp_path):
		process = start ([
			"python3", "-u", str (UPLOADS_SCRIPT), UPLOADS_ADDRESS, str (UPLOADS_PORT), str (tmp_path),
			str (request.param), str (PROBE_VALUES[PROBE_FIELD]["Cerver.cerver_data"])
		])
		assert wait_listening (process, UPLOADS_PORT), output (process)

		yield tmp_path

		assert stop (process) == 0, output (process)

	@pytest.fixture
	def connection (self, uploads):
		with socket.create_connection ((UPLOADS_ADDRESS, UPLOADS_PORT), timeout=WAIT_SECONDS) as connection:
			yield connection

	@pytest.mark.parametrize ("uploads", [FAST_RATE], indirect=True)
	def test_a_slow_client_is_cut (self, uploads, connection):
		upload_start (connection, len (MEDIUM_PIECE) * PIECES)

		assert PIECES_MINIMUM < upload_pieces (connection, MEDIUM_PIECE) < PIECES
		assert os.listdir (uploads) == []

	@pytest.mark.parametrize ("uploads", [FAST_RATE], indirect=True)
	def test_a_client_that_keeps_the_rate_is_not_cut (self, uploads, connection):
		upload_start (connection, len (FAST_DATA))
		connection.sendall (FAST_DATA)

		assert saved_wait (uploads, FAST_DATA)

	@pytest.mark.parametrize ("uploads", [0], indirect=True)
	def test_a_slow_client_without_a_rate (self, uploads, connection):
		upload_start (connection, len (SLOW_PIECE) * PIECES)

		assert upload_pieces (connection, SLOW_PIECE) == PIECES
		assert saved_wait (uploads, SLOW_PIECE * PIECES)
