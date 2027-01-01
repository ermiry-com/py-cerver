"""The threads of e2e/pressure.py with clients that ask for a big response and never read it: the relief of the pool
ends one of those responses for the request that waits, and without it, the default, the request waits for the send
timeout.
"""

import pytest
import socket
import time
from pathlib import Path

from e2e.conftest import SERVER_ADDRESS, output, start, stop, wait_listening

pytestmark = [pytest.mark.e2e]

PRESSURE_SCRIPT = Path (__file__).parent / "pressure.py"

PRESSURE_PORT = 8265

# as many as the threads of e2e/pressure.py
N_STOPPED_CLIENTS = 2
RECEIVE_BUFFER_SIZE = 1 << 12

# the clients that do not read have every thread before the other request is sent
STOPPED_SECONDS = 1

# the send timeout of e2e/pressure.py is 12 seconds, the relief takes around three
RELIEF_SECONDS = 9
READ_SECONDS = 30
READ_SIZE = 1 << 12

def request (url: str) -> bytes:
	return f"GET /api/pressure/{url} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode ("utf-8")

def stopped_client () -> socket.socket:
	connection = socket.socket (socket.AF_INET, socket.SOCK_STREAM)
	connection.setsockopt (socket.SOL_SOCKET, socket.SO_RCVBUF, RECEIVE_BUFFER_SIZE)
	connection.settimeout (READ_SECONDS)
	connection.connect ((SERVER_ADDRESS, PRESSURE_PORT))
	connection.sendall (request ("big"))

	return connection

def cuts_get () -> tuple[int, float]:
	"""Returns the responses that ended by the relief, and the seconds that the answer took."""
	begin = time.monotonic ()

	with socket.create_connection ((SERVER_ADDRESS, PRESSURE_PORT), READ_SECONDS) as connection:
		connection.sendall (request ("cuts"))

		response = b""
		chunk = connection.recv (READ_SIZE)
		while (chunk):
			response += chunk
			chunk = connection.recv (READ_SIZE)

	return int (response.split (b"\r\n\r\n", 1)[1]), time.monotonic () - begin

@pytest.mark.parametrize ("relief", [True, False])
def test_request_behind_clients_that_do_not_read (relief):
	server = start (["python3", "-u", str (PRESSURE_SCRIPT), str (PRESSURE_PORT), str (int (relief))])
	clients = []

	try:
		assert wait_listening (server, PRESSURE_PORT), output (server)

		clients = [stopped_client () for _ in range (N_STOPPED_CLIENTS)]
		time.sleep (STOPPED_SECONDS)

		cuts, seconds = cuts_get ()

		if (relief):
			assert cuts > 0
			assert seconds < RELIEF_SECONDS

		else:
			assert cuts == 0
			assert seconds > RELIEF_SECONDS

	finally:
		for client in clients:
			client.close ()

		assert stop (server) == 0, output (server)
