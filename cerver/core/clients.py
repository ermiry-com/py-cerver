"""The clients of a cerver: anyone that connects to it, its connections and how the cerver drops them."""

from ctypes import POINTER
from ctypes import c_int, c_int32, c_char_p, c_void_p, c_uint8, c_size_t
from typing import TypeAlias

from ..lib import lib_function

from ..network.network import SockaddrStoragePointer

__all__ = [
	"ClientConnectionsStatus",
	"CLIENT_CONNECTIONS_STATUS_NONE", "CLIENT_CONNECTIONS_STATUS_ERROR",
	"CLIENT_CONNECTIONS_STATUS_ONE", "CLIENT_CONNECTIONS_STATUS_DROPPED",
	"client_connections_status_to_string", "client_connections_status_description",
	"client_create_with_connection",
	"client_disconnect", "client_got_disconnected", "client_drop",
	"client_connection_add", "client_connection_remove", "client_connection_drop",
	"client_remove_connection_with_sock_fd",
	"client_get_with_sock_fd", "client_get_with_session_id", "client_broadcast_to_all_avl",
	"cerver_broadcast_to_all_clients"
]

ClientConnectionsStatus: TypeAlias = c_int # type: ignore

CLIENT_CONNECTIONS_STATUS_NONE = 0
CLIENT_CONNECTIONS_STATUS_ERROR = 1
CLIENT_CONNECTIONS_STATUS_ONE = 2
CLIENT_CONNECTIONS_STATUS_DROPPED = 3

client_connections_status_to_string = lib_function (
	"client_connections_status_to_string", [ClientConnectionsStatus], c_char_p,
	"""Returns the name of a connections status.

	Args:
		status: A CLIENT_CONNECTIONS_STATUS_* value.

	Returns:
		The name, as bytes.
	"""
)

client_connections_status_description = lib_function (
	"client_connections_status_description", [ClientConnectionsStatus], c_char_p,
	"""Returns the description of a connections status.

	Args:
		status: A CLIENT_CONNECTIONS_STATUS_* value.

	Returns:
		The description, as bytes.
	"""
)

client_create_with_connection = lib_function (
	"client_create_with_connection", [c_void_p, c_int32, SockaddrStoragePointer], c_void_p,
	"""Creates a client of a cerver with a connection for an accepted socket.

	Args:
		cerver: The cerver.
		sock_fd: The socket.
		address: The SockaddrStorage of the peer.

	Returns:
		The Client.
	"""
)

client_disconnect = lib_function (
	"client_disconnect", [c_void_p], c_uint8,
	"""Closes every connection of a client.

	Args:
		client: The client.

	Returns:
		0 on success, 1 on error.
	"""
)

client_got_disconnected = lib_function (
	"client_got_disconnected", [c_void_p], None,
	"""Clears the data of a client that the cerver disconnected.

	Args:
		client: The client.
	"""
)

client_drop = lib_function (
	"client_drop", [c_void_p, c_void_p], None,
	"""Unregisters a client from a cerver and deletes it.

	While the cerver receives from its connections they are asked to end: the call does not wait, and the last of
	their threads deletes the client. The delete_data of its data then runs later and in another thread, so what it
	uses must not be released after the call.

	The cerver also deletes a client that disconnects: another thread can only call it once, and with a client that is
	still in the cerver.

	Args:
		cerver: The cerver.
		client: The client, it can not be used after the call.
	"""
)

client_connection_add = lib_function (
	"client_connection_add", [c_void_p, c_void_p], c_uint8,
	"""Adds a connection to a client, without registering it anywhere else.

	Args:
		client: The client.
		connection: The connection.

	Returns:
		0 on success, 1 on error.
	"""
)

client_connection_remove = lib_function (
	"client_connection_remove", [c_void_p, c_void_p], c_uint8,
	"""Removes a connection from a client, without deleting it.

	From then on the connection belongs to the caller, that releases it with connection_delete (). Its
	thread can still use the client: release the connection before client_teardown (), that waits for that thread
	without waking it up.

	In a TCP cerver, the actions of CERVER_EVENT_CLIENT_SUCCESS_AUTH, CERVER_EVENT_CLIENT_CONNECTED and
	CERVER_EVENT_CLIENT_NEW_CONNECTION that run without their own thread can do it with the connection of their event,
	unless they created a lobby with its client or joined it to one. A client without more connections is deleted when
	the actions return.

	It waits for the threads that send to the lobbies of a game cerver: it must not be called with a lock that the
	methods of their game types take.

	Args:
		client: The client.
		connection: The connection.

	Returns:
		0 on success, 1 on error, if it is not a connection of the client, if it is already ending, and the client
		deletes it, or if a thread of the cerver already receives from it.
	"""
)

client_connection_drop = lib_function (
	"client_connection_drop", [c_void_p, c_void_p, c_void_p], c_uint8,
	"""Closes a connection, removes it from its client and deletes it.

	While the cerver receives from the connection it is asked to end: the call does not wait, and its thread removes
	it, and the client with its last connection.

	Args:
		cerver: The cerver.
		client: The client.
		connection: The connection, it can not be used after a successful call.

	Returns:
		0 when it was dropped or asked to end, 1 on error or if it is not a connection of the client.
	"""
)

client_remove_connection_with_sock_fd = lib_function (
	"client_remove_connection_with_sock_fd", [c_void_p, c_void_p, c_int32], ClientConnectionsStatus,
	"""Drops the connection of a socket, and the client of the cerver if it was its last one.

	Args:
		cerver: The cerver.
		client: The client.
		sock_fd: The socket of the connection.

	Returns:
		A CLIENT_CONNECTIONS_STATUS_* value, CLIENT_CONNECTIONS_STATUS_ERROR for a socket that the client does not
		have. A client without connections is dropped with any socket.
	"""
)

client_get_with_sock_fd = lib_function (
	"client_get_with_sock_fd", [c_void_p, c_int32], c_void_p,
	"""Returns the client of a cerver that has the connection of a socket.

	Args:
		cerver: The cerver.
		sock_fd: The socket.

	Returns:
		The client, None if there is none.
	"""
)

client_get_with_session_id = lib_function (
	"client_get_with_session_id", [c_void_p, c_char_p], c_void_p,
	"""Returns the client of a cerver with sessions that has a session id.

	Args:
		cerver: The cerver.
		session_id: The session id, as bytes.

	Returns:
		The client, None if there is none.
	"""
)

client_broadcast_to_all_avl = lib_function (
	"client_broadcast_to_all_avl", [c_void_p, c_void_p, c_void_p], None,
	"""Sends a packet to the clients of a node of the tree of a cerver and of its subtrees.

	The tree can change after its root is read, so cerver_broadcast_to_all_clients () is the one that sends to every
	client. A node that is not in the tree gets nothing, and an error is logged.

	Args:
		node: An AVLNode of the clients of the cerver.
		cerver: The cerver.
		packet: The Packet.
	"""
)

cerver_broadcast_to_all_clients = lib_function (
	"cerver_broadcast_to_all_clients", [c_void_p, c_void_p, POINTER (c_size_t)], c_uint8,
	"""Sends a packet to every connection of every client of a cerver (since cerver 2.1b-40).

	The clients can connect and leave meanwhile. It waits for a client that does not read, up to the send timeout of its
	connection. The clients of an UDP cerver do not get it.

	Args:
		cerver: The cerver.
		packet: The Packet, ready to be sent and still of the caller; two threads can not send the same one.
		sent: byref () of a c_size_t that gets the connections that received the packet, or None.

	Returns:
		0 when it was sent, also if a connection failed; 1 for an UDP cerver, one that has not started, or an error.
	"""
)
