"""TLS of a cerver: its settings, its reload without a restart and its stats (cerver/tls/cerver.h)."""

from ctypes import c_bool, c_int, c_uint, c_uint8, c_void_p

from ..lib import lib_function

from .tls import TlsStatsPointer

__all__ = [
	"cerver_set_tls", "cerver_has_tls", "cerver_tls_reload",
	"cerver_tls_set_reload_signal", "cerver_tls_set_reload_watch", "cerver_tls_get_stats"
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
	alive end with the previous ones, that are kept when the new ones fail.

	Returns:
		0 when the new certificates are in use.
	"""
)

cerver_tls_set_reload_signal = lib_function (
	"cerver_tls_set_reload_signal", [c_void_p, c_int], None,
	"""Reloads the certificates when the process gets the signal (like SIGHUP), 0 turns it off."""
)

cerver_tls_set_reload_watch = lib_function (
	"cerver_tls_set_reload_watch", [c_void_p, c_bool, c_uint], None,
	"""Reloads the certificates when their files change (inotify), after the debounce in
	milliseconds (0 uses the default)."""
)

cerver_tls_get_stats = lib_function (
	"cerver_tls_get_stats", [c_void_p, TlsStatsPointer], c_uint8,
	"""Copies the stats of TLS of a cerver into a TlsStats."""
)
