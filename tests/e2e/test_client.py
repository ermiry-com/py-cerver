"""A client of pycerver against an echo cerver of pycerver (e2e/echo.py), over TCP and UDP,
in IPv4 and in IPv6 loopback: packets, handlers, events and the teardown of both sides, and the
stats requests of a client over TCP (since 1.1.6).
"""

import pytest
import threading
import time
from ctypes import POINTER, cast
from pathlib import Path

from cerver import handler_create, handler_set_direct_handle, HandlerMethod
from cerver.callbacks import callback_wrap
from cerver.client import client_create, client_connection_create, client_connect_and_start
from cerver.client import client_set_app_handlers, client_teardown, client_event_on, client_set_name
from cerver.client import client_connection_end, CLIENT_EVENT_CONNECTED
from cerver.client import client_event_register, client_event_data_delete, ClientEventDataPointer
from cerver.client import ClientEventWork, CLIENT_EVENT_CERVER_STATS, client_request_cerver_stats
from cerver.client import client_request_cerver_stats_with_fields
from cerver.core import CerverStatsSummaryPointer
from cerver.core import CERVER_STATS_FIELD_CONNECTED_CLIENTS, CERVER_STATS_FIELD_RECEIVED_PACKETS
from cerver.core import connection_get_state, connection_state_string
from cerver.core import CONNECTION_STATE_READY, CONNECTION_STATE_WORKING
from cerver.core import Packet, PACKET_TYPE_APP, packet_send_data, packet_data
from cerver.network import PROTOCOL_TCP, PROTOCOL_UDP

from e2e.conftest import output, start, stop

pytestmark = [pytest.mark.e2e]

ECHO_SCRIPT = Path (__file__).parent / "echo.py"

ECHO_PORT = 8095

# what a TCP and an UDP cerver log when they are ready
READY_MESSAGES = ("ready", "receives UDP datagrams")
POLL_SECONDS = 0.1

# a started connection receives its packets in its own thread
CONNECTED_STATES = (CONNECTION_STATE_READY, CONNECTION_STATE_WORKING)

READY_SECONDS = 16
ANSWER_SECONDS = 8

MESSAGES = [b"first", b"second", "ñandú".encode ("utf-8")]

PAIRS = [
	("tcp", "127.0.0.1", PROTOCOL_TCP), ("tcp", "::1", PROTOCOL_TCP),
	("udp", "127.0.0.1", PROTOCOL_UDP), ("udp", "::1", PROTOCOL_UDP)
]

TCP_ADDRESSES = ["127.0.0.1", "::1"]

# the argument of echo.py that enables the stats requests
STATS_ARGUMENT = "stats"

# a cerver without the stats requests does not answer: the client waits this long for nothing
STATS_SILENCE_SECONDS = 2

class EchoClient:
	"""A client of pycerver that keeps the data of the answers of the echo cerver."""

	def __init__ (self, address: str, protocol: int):
		self.answers = []
		self.answered = threading.Condition ()
		self.connected = threading.Event ()

		self.client = client_create ()
		client_set_name (self.client, b"pycerver-e2e-client")

		handler = handler_create (callback_wrap (self.receive, HandlerMethod))
		handler_set_direct_handle (handler, True)
		client_set_app_handlers (self.client, handler, None)

		client_event_on (self.client, CLIENT_EVENT_CONNECTED, lambda client, connection: self.connected.set ())

		self.connection = client_connection_create (
			self.client, address.encode ("utf-8"), ECHO_PORT, protocol, ":" in address
		)

	def receive (self, packet_ptr: int) -> None:
		with self.answered:
			self.answers.append (packet_data (cast (packet_ptr, POINTER (Packet))))
			self.answered.notify_all ()

	def send (self, data: bytes) -> int:
		return packet_send_data (PACKET_TYPE_APP, 0, data, None, self.client, self.connection)

	def wait_answers (self, count: int) -> bool:
		with self.answered:
			return self.answered.wait_for (lambda: len (self.answers) >= count, ANSWER_SECONDS)

	def end (self) -> None:
		client_connection_end (self.client, self.connection)
		client_teardown (self.client)

class StatsClient (EchoClient):
	"""An echo client that also keeps the CerverStatsSummary of each CLIENT_EVENT_CERVER_STATS."""

	def __init__ (self, address: str, protocol: int):
		super ().__init__ (address, protocol)

		self.stats = []
		self.stats_received = threading.Condition ()

		# the wrapped work stays alive with the client
		self.stats_work = callback_wrap (self.stats_event, ClientEventWork)
		client_event_register (
			self.client, CLIENT_EVENT_CERVER_STATS, self.stats_work, None, None, False, False
		)

	def stats_event (self, event_data_ptr: int) -> None:
		try:
			event_data = cast (event_data_ptr, ClientEventDataPointer).contents
			summary = cast (event_data.response_data, CerverStatsSummaryPointer).contents
			with self.stats_received:
				self.stats.append ((summary.connected_clients, summary.received_packets, summary.total_clients))
				self.stats_received.notify_all ()

		finally:
			client_event_data_delete (event_data_ptr)

	def request_stats (self, fields = None) -> int:
		if (fields is None):
			return client_request_cerver_stats (self.client, self.connection)

		return client_request_cerver_stats_with_fields (self.client, self.connection, fields)

	def wait_stats (self, seconds: float) -> bool:
		with self.stats_received:
			return self.stats_received.wait_for (lambda: len (self.stats) > 0, seconds)

def wait_ready (server) -> bool:
	"""Waits until the cerver logs that it is ready, the way to know it for UDP too."""
	def ready () -> bool:
		text = output (server)
		return any (message in text for message in READY_MESSAGES)

	deadline = time.monotonic () + READY_SECONDS
	while ((time.monotonic () < deadline) and (server.poll () is None) and (not ready ())):
		time.sleep (POLL_SECONDS)

	return ready ()

@pytest.mark.parametrize ("transport, address, protocol", PAIRS)
def test_echo (transport, address, protocol):
	server = start (["python3", "-u", str (ECHO_SCRIPT), transport, address, str (ECHO_PORT)])

	client = None
	try:
		assert wait_ready (server), output (server)

		client = EchoClient (address, protocol)
		assert client_connect_and_start (client.client, client.connection) == 0, output (server)
		state = connection_get_state (client.connection)
		assert state in CONNECTED_STATES, connection_state_string (state)

		for message in MESSAGES:
			assert client.send (message) == 0

		assert client.wait_answers (len (MESSAGES)), f"answers {client.answers}\n{output (server)}"
		assert sorted (client.answers) == sorted (MESSAGES)

	finally:
		if (client):
			client.end ()

		assert stop (server) == 0, output (server)

def stats_exchange (address: str, arguments: list, seconds: float, fields = None) -> list:
	"""Sends the messages to an echo cerver, asks for its stats and returns the summaries received."""
	server = start (["python3", "-u", str (ECHO_SCRIPT), "tcp", address, str (ECHO_PORT)] + arguments)

	client = None
	try:
		assert wait_ready (server), output (server)

		client = StatsClient (address, PROTOCOL_TCP)
		assert client_connect_and_start (client.client, client.connection) == 0, output (server)

		for message in MESSAGES:
			assert client.send (message) == 0

		assert client.wait_answers (len (MESSAGES)), f"answers {client.answers}\n{output (server)}"

		assert client.request_stats (fields) == 0
		client.wait_stats (seconds)

		return list (client.stats)

	finally:
		if (client):
			client.end ()

		assert stop (server) == 0, output (server)

@pytest.mark.parametrize ("address", TCP_ADDRESSES)
def test_stats_requests (address):
	stats = stats_exchange (address, [STATS_ARGUMENT], ANSWER_SECONDS)

	assert len (stats) == 1
	connected_clients, received_packets, total_clients = stats[0]
	assert connected_clients == 1
	assert received_packets >= len (MESSAGES)
	assert total_clients >= 1

# the fields that were not asked for come in 0 (since 1.1.7)
@pytest.mark.parametrize ("address", TCP_ADDRESSES)
def test_stats_requests_fields (address):
	fields = CERVER_STATS_FIELD_CONNECTED_CLIENTS | CERVER_STATS_FIELD_RECEIVED_PACKETS
	stats = stats_exchange (address, [STATS_ARGUMENT], ANSWER_SECONDS, fields)

	assert len (stats) == 1
	connected_clients, received_packets, total_clients = stats[0]
	assert connected_clients == 1
	assert received_packets >= len (MESSAGES)
	assert total_clients == 0

@pytest.mark.parametrize ("address", TCP_ADDRESSES)
def test_stats_requests_disabled (address):
	assert stats_exchange (address, [], STATS_SILENCE_SECONDS) == []
