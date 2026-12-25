"""TLS of a cerver: its settings, its reload without a restart and its stats (cerver/tls/cerver.h)."""

from ctypes import c_bool, c_int, c_uint, c_uint8, c_uint32, c_void_p

from ..lib import lib_function

from .tls import TlsStatsPointer

__all__ = [
	"cerver_set_tls", "cerver_has_tls", "cerver_tls_reload",
	"cerver_tls_set_reload_signal", "cerver_tls_set_reload_watch", "cerver_tls_get_stats",
	"cerver_listener_set_tls", "cerver_listener_disable_tls", "cerver_listener_has_tls",
	"cerver_listener_tls_get_stats", "cerver_listener_tls_set_reload_signal",
	"cerver_listener_tls_set_reload_watch"
]

cerver_set_tls = lib_function (
	"cerver_set_tls", [c_void_p, c_void_p], c_uint8,
	"""Sets the TLS of a TCP cerver that has not started; the cerver takes the settings, also when
	it fails. A cerver with CERVER_HANDLER_TYPE_EVENTS runs its handshakes in its event loops (cerver 2.1b-23).

	Returns:
		0 when the cerver uses TLS; the certificates are validated by cerver_start ().
	"""
)

cerver_has_tls = lib_function (
	"cerver_has_tls", [c_void_p], c_bool,
	"""Returns whether a cerver uses TLS."""
)

cerver_tls_reload = lib_function (
	"cerver_tls_reload", [c_void_p], c_uint8,
	"""Reads and validates the certificates again: the new connections use them, the ones that are
	alive end with the previous ones, that are kept when the new ones fail. Since cerver 2.1b-30 it also reloads
	the ones of the listeners with their own TLS. A key with a password can not be read, nobody is asked for it.

	Returns:
		0 when all the new certificates are in use, 1 when the ones of the cerver or of a listener failed,
		or without TLS.
	"""
)

cerver_tls_set_reload_signal = lib_function (
	"cerver_tls_set_reload_signal", [c_void_p, c_int], None,
	"""Reloads the certificates when the process gets the signal (like SIGHUP), 0 turns it off."""
)

cerver_tls_set_reload_watch = lib_function (
	"cerver_tls_set_reload_watch", [c_void_p, c_bool, c_uint], None,
	"""Reloads the certificates when their files change (inotify), after the debounce in
	milliseconds (0 uses the default). The files of the authorities are watched too: ca_file, and the ones of ca_path
	also when one of them is removed."""
)

cerver_tls_get_stats = lib_function (
	"cerver_tls_get_stats", [c_void_p, TlsStatsPointer], c_uint8,
	"""Copies the stats of TLS of a cerver into a TlsStats."""
)

cerver_listener_set_tls = lib_function (
	"cerver_listener_set_tls", [c_void_p, c_uint32, c_void_p], c_uint8,
	"""Sets the TLS of one listener of a TCP cerver that has not started, that does not use the one of its
	cerver anymore (cerver 2.1b-30); the cerver takes the settings, also when it fails.

	Returns:
		0 when the listener uses its own TLS, 1 for a listener that does not exist.
	"""
)

cerver_listener_disable_tls = lib_function (
	"cerver_listener_disable_tls", [c_void_p, c_uint32], c_uint8,
	"""Makes a listener not use TLS, even when its cerver does; a TLS of its own is deleted.

	Returns:
		0 when the listener does not use TLS, 1 for one that does not exist.
	"""
)

cerver_listener_has_tls = lib_function (
	"cerver_listener_has_tls", [c_void_p, c_uint32], c_bool,
	"""Returns whether the connections of a listener use TLS, its own or the one of its cerver."""
)

cerver_listener_tls_get_stats = lib_function (
	"cerver_listener_tls_get_stats", [c_void_p, c_uint32, TlsStatsPointer], c_uint8,
	"""Copies the stats of the TLS that a listener uses into a TlsStats; the listeners that use the one of
	their cerver share them.

	Returns:
		0 when they were copied, 1 for a listener without TLS.
	"""
)

cerver_listener_tls_set_reload_signal = lib_function (
	"cerver_listener_tls_set_reload_signal", [c_void_p, c_uint32, c_int], c_uint8,
	"""Works like cerver_tls_set_reload_signal () for a listener with its own TLS.

	Returns:
		0 when it was set, 1 for a listener without a TLS of its own.
	"""
)

cerver_listener_tls_set_reload_watch = lib_function (
	"cerver_listener_tls_set_reload_watch", [c_void_p, c_uint32, c_bool, c_uint], c_uint8,
	"""Works like cerver_tls_set_reload_watch () for a listener with its own TLS.

	Returns:
		0 when it was set, 1 for a listener without a TLS of its own.
	"""
)
