"""TLS of a client: its TCP connections run their handshake after their connect (cerver/tls/client.h)."""

from ctypes import c_uint8, c_void_p

from ..lib import lib_function

from .tls import TlsStatsPointer

__all__ = ["client_set_tls", "client_tls_get_stats"]

client_set_tls = lib_function (
	"client_set_tls", [c_void_p, c_void_p], c_uint8,
	"""Sets the TLS of the TCP connections of a client; the client takes the settings, also when it
	fails. The certificate of the cerver is always verified, with its name in the SAN."""
)

client_tls_get_stats = lib_function (
	"client_tls_get_stats", [c_void_p, TlsStatsPointer], c_uint8,
	"""Copies the stats of TLS of a client into a TlsStats."""
)
