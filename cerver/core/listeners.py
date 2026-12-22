"""The addresses and ports where a cerver listens (cerver/core/listener.h, since cerver 2.1b-30).

The main listener, CERVER_LISTENER_MAIN, is the one of cerver_set_bind_address () and the port of the cerver.
listener_add () adds another one before the cerver starts and returns its id, that names it everywhere else:
the listener of a connection, of a group of routes, or of a TLS of its own (cerver.tls).
"""

from ctypes import POINTER
from ctypes import c_void_p, c_char_p, c_uint, c_uint16, c_uint32, c_uint64

from ..lib import lib_function, lib_c_string

__all__ = [
	"CERVER_LISTENER_MAIN",
	"cerver_listener_add", "cerver_get_n_listeners",
	"cerver_listener_get_port", "cerver_listener_get_accepted",
	"listener_add"
]

# the listener of cerver_set_bind_address () and the port of the cerver
CERVER_LISTENER_MAIN = 0

# a bigger port does not fit in the uint16_t of cerver, that would listen in another one
LISTENER_MAX_PORT = 65535

cerver_listener_add = lib_function (
	"cerver_listener_add", [c_void_p, c_char_p, c_uint16, POINTER (c_uint32)], c_uint,
	"""Adds another address where a TCP cerver listens, before it starts; listener_add () returns its id.

	The address is bound when the cerver starts: with one that can not be bound, like a repeated one, it does not
	start. "0.0.0.0" and "::" in the same port need cerver_set_ipv6_only (). With CERVER_HANDLER_TYPE_THREADS, a signal
	with a handler that gets to the thread of cerver_start () stops the cerver, also with SA_RESTART.

	Args:
		cerver: The cerver.
		address: The literal IPv4 or IPv6 address, as bytes, None for every address.
		port: The port, 0 for any free one (see cerver_listener_get_port ()).
		listener_id: A c_uint32 where its id is written, or None.

	Returns:
		0 on success, 1 on error.
	"""
)

cerver_get_n_listeners = lib_function (
	"cerver_get_n_listeners", [c_void_p], c_uint32,
	"""Returns how many listeners a cerver has, with the main one.

	Args:
		cerver: The cerver.

	Returns:
		The number of listeners.
	"""
)

cerver_listener_get_port = lib_function (
	"cerver_listener_get_port", [c_void_p, c_uint32], c_uint16,
	"""Returns the port of a listener: the one that was asked for until the cerver starts, then the real one.

	Args:
		cerver: The cerver.
		listener_id: The listener, CERVER_LISTENER_MAIN or an id of listener_add ().

	Returns:
		The port, 0 for a listener that does not exist, and for one of any free port before the cerver starts.
	"""
)

cerver_listener_get_accepted = lib_function (
	"cerver_listener_get_accepted", [c_void_p, c_uint32], c_uint64,
	"""Returns the connections that a listener accepted.

	Args:
		cerver: The cerver.
		listener_id: The listener, CERVER_LISTENER_MAIN or an id of listener_add ().

	Returns:
		The connections.
	"""
)

def listener_add (cerver: int, port: int, address: str | bytes | None = None) -> int:
	"""Adds another address where a cerver listens, before it starts, see cerver_listener_add ().

	Args:
		cerver: The cerver.
		port: The port, 0 for any free one (see cerver_listener_get_port ()).
		address: The literal IPv4 or IPv6 address, None for every address.

	Returns:
		The id of the listener.

	Raises:
		ValueError: If the port is out of range, or cerver could not add it: an invalid address, an UDP cerver or
			one that already started.
	"""
	if (not (0 <= port <= LISTENER_MAX_PORT)):
		raise ValueError (f"Invalid port {port} of a listener")

	listener_id = c_uint32 ()

	if (cerver_listener_add (cerver, lib_c_string (address), port, listener_id)):
		raise ValueError (f"Failed to add the listener of the port {port}, see the log of the cerver")

	return listener_id.value
