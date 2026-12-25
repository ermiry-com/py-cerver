"""TLS: the settings of a cerver or a client, the certificate of a peer and the stats.

TLS 1.2 and 1.3 through the provider of the cryptography of cerver (OpenSSL 3); the defaults
follow RFC 9325. A cerver or a client takes the settings that are given to it: they must not be
deleted after cerver_set_tls () or client_set_tls ().
"""

from ctypes import POINTER, Structure
from ctypes import c_bool, c_char, c_char_p, c_int, c_int64, c_uint, c_uint8, c_uint32, c_uint64, c_long, c_void_p
from typing import TypeAlias

from ..lib import lib_function

__all__ = [
	"TLS_HANDSHAKE_TIMEOUT_MILLISECONDS_DEFAULT", "TLS_HANDSHAKE_THREADS_DEFAULT",
	"TLS_TICKET_KEYS_ROTATION_SECONDS", "TLS_TICKET_KEYS_MAX", "TLS_EARLY_DATA_MAX_SIZE", "TLS_SESSION_CACHE_SIZE",
	"TLS_RELOAD_DEBOUNCE_MILLISECONDS_DEFAULT", "TLS_CERTIFICATE_EXPIRY_WARNING_DAYS",
	"TLS_CERTIFICATE_FINGERPRINT_SIZE", "TLS_FAILURE_COUNT",
	"TlsVersion", "TLS_VERSION_NONE", "TLS_VERSION_1_2", "TLS_VERSION_1_3",
	"TlsClientVerify", "TLS_CLIENT_VERIFY_NONE", "TLS_CLIENT_VERIFY_OPTIONAL", "TLS_CLIENT_VERIFY_REQUIRED",
	"TlsFailure",
	"TLS_FAILURE_NONE", "TLS_FAILURE_TIMEOUT", "TLS_FAILURE_CLOSED", "TLS_FAILURE_PROTOCOL",
	"TLS_FAILURE_CERTIFICATE", "TLS_FAILURE_ALPN", "TLS_FAILURE_SYSTEM", "TLS_FAILURE_MEMORY",
	"TLS_FAILURE_REJECTED",
	"tls_version_to_string", "tls_client_verify_description", "tls_failure_description",
	"TlsSettingsPointer",
	"tls_settings_create", "tls_settings_delete",
	"tls_settings_add_certificate", "tls_settings_set_key_store", "tls_settings_set_min_version",
	"tls_settings_set_ciphers", "tls_settings_set_groups", "tls_settings_set_alpn", "tls_settings_set_ca",
	"tls_settings_set_client_verify", "tls_settings_set_client_certificate", "tls_settings_set_server_name",
	"tls_settings_set_tickets", "tls_settings_set_ticket_keys", "tls_settings_set_early_data",
	"tls_settings_set_ocsp_stapling", "tls_settings_set_ocsp_responder", "tls_settings_set_ktls",
	"tls_settings_set_handshake_timeout_milliseconds", "tls_settings_set_handshake_threads",
	"TlsCertificate", "TlsCertificatePointer", "tls_certificate_get_pem",
	"TlsStats", "TlsStatsPointer"
]

TLS_HANDSHAKE_TIMEOUT_MILLISECONDS_DEFAULT = 8192
TLS_HANDSHAKE_THREADS_DEFAULT = 4
TLS_TICKET_KEYS_ROTATION_SECONDS = 4096
TLS_TICKET_KEYS_MAX = 8
TLS_EARLY_DATA_MAX_SIZE = 1 << 16
TLS_SESSION_CACHE_SIZE = 4096
TLS_RELOAD_DEBOUNCE_MILLISECONDS_DEFAULT = 1024
TLS_CERTIFICATE_EXPIRY_WARNING_DAYS = 16
TLS_CERTIFICATE_FINGERPRINT_SIZE = 65
TLS_FAILURE_COUNT = 9

TlsVersion: TypeAlias = c_int # type: ignore

TLS_VERSION_NONE = 0
TLS_VERSION_1_2 = 1
TLS_VERSION_1_3 = 2

TlsClientVerify: TypeAlias = c_int # type: ignore

TLS_CLIENT_VERIFY_NONE = 0
TLS_CLIENT_VERIFY_OPTIONAL = 1
TLS_CLIENT_VERIFY_REQUIRED = 2

TlsFailure: TypeAlias = c_int # type: ignore

TLS_FAILURE_NONE = 0
TLS_FAILURE_TIMEOUT = 1
TLS_FAILURE_CLOSED = 2
TLS_FAILURE_PROTOCOL = 3
TLS_FAILURE_CERTIFICATE = 4
TLS_FAILURE_ALPN = 5
TLS_FAILURE_SYSTEM = 6
TLS_FAILURE_MEMORY = 7
TLS_FAILURE_REJECTED = 8

tls_version_to_string = lib_function (
	"tls_version_to_string", [TlsVersion], c_char_p,
	"""Returns the string of a version, like b"TLS 1.3"."""
)

tls_client_verify_description = lib_function (
	"tls_client_verify_description", [TlsClientVerify], c_char_p,
	"""Returns the description of what a cerver asks of the certificates of its clients."""
)

tls_failure_description = lib_function (
	"tls_failure_description", [TlsFailure], c_char_p,
	"""Returns the description of the reason why a handshake failed."""
)

TlsSettingsPointer: TypeAlias = c_void_p # type: ignore

tls_settings_create = lib_function (
	"tls_settings_create", [], c_void_p,
	"""Creates the settings with the defaults of RFC 9325.

	Returns:
		The settings, that a cerver or a client takes; None without memory.
	"""
)

tls_settings_delete = lib_function (
	"tls_settings_delete", [c_void_p], None,
	"""Deletes settings that were never given to a cerver or a client."""
)

tls_settings_add_certificate = lib_function (
	"tls_settings_add_certificate", [c_void_p, c_char_p, c_char_p], c_uint8,
	"""Adds a certificate (a PEM file with its chain) and its key (a PEM file or an URI like
	b"pkcs11:..."); the first one is the default, the others are chosen by SNI.

	Returns:
		0 when the paths were kept, they are validated when the cerver starts.
	"""
)

tls_settings_set_key_store = lib_function (
	"tls_settings_set_key_store", [c_void_p, c_char_p, c_char_p], c_uint8,
	"""Loads a key store of the provider (like b"pkcs11") for the keys given as an URI."""
)

tls_settings_set_min_version = lib_function (
	"tls_settings_set_min_version", [c_void_p, TlsVersion], None,
	"""Sets the oldest version: TLS_VERSION_1_2 (the default) or TLS_VERSION_1_3."""
)

tls_settings_set_ciphers = lib_function (
	"tls_settings_set_ciphers", [c_void_p, c_char_p, c_char_p], c_uint8,
	"""Sets the ciphers of TLS 1.2 and of TLS 1.3 by their IANA names separated by ':', None keeps
	the default."""
)

tls_settings_set_groups = lib_function (
	"tls_settings_set_groups", [c_void_p, c_char_p], c_uint8,
	"""Sets the groups of the key exchange separated by ':'."""
)

tls_settings_set_alpn = lib_function (
	"tls_settings_set_alpn", [c_void_p, c_char_p], c_uint8,
	"""Sets the application protocols (ALPN) separated by ',', the preferred first."""
)

tls_settings_set_ca = lib_function (
	"tls_settings_set_ca", [c_void_p, c_char_p, c_char_p], c_uint8,
	"""Sets the trusted authorities: a PEM file and / or a folder of certificates by their hash. To stop trusting
	one, remove its file and reload the cerver: until then its clients can still connect. The revocation lists (CRL)
	of the file are not used."""
)

tls_settings_set_client_verify = lib_function (
	"tls_settings_set_client_verify", [c_void_p, TlsClientVerify], None,
	"""Sets what a cerver asks of the certificates of its clients (mTLS)."""
)

tls_settings_set_client_certificate = lib_function (
	"tls_settings_set_client_certificate", [c_void_p, c_char_p, c_char_p], c_uint8,
	"""Sets the certificate and the key that a client presents to its cerver."""
)

tls_settings_set_server_name = lib_function (
	"tls_settings_set_server_name", [c_void_p, c_char_p], c_uint8,
	"""Sets the name that a client asks for and verifies, instead of the host it connects to."""
)

tls_settings_set_tickets = lib_function (
	"tls_settings_set_tickets", [c_void_p, c_bool], None,
	"""Turns the session tickets on (the default) or off."""
)

tls_settings_set_ticket_keys = lib_function (
	"tls_settings_set_ticket_keys", [c_void_p, c_char_p], c_uint8,
	"""Sets a file with the keys of the tickets (80 bytes each), shared between processes. The first one encrypts,
	and the first TLS_TICKET_KEYS_MAX decrypt: the ones after them are not read, and a warning is logged."""
)

tls_settings_set_early_data = lib_function (
	"tls_settings_set_early_data", [c_void_p, c_uint32], c_uint8,
	"""Turns on the early data of TLS 1.3 (0-RTT), off by default; a request that is not idempotent is answered
	with 425. With it each session of TLS 1.3 is used only once: it is not resumed after a reload, nor by another
	process that shares the keys of the tickets.

	Args:
		settings: The TlsSettings.
		max_bytes: The most bytes of early data, at most TLS_EARLY_DATA_MAX_SIZE; 0 turns it off.

	Returns:
		0 when it was kept, 1 with NULL settings or with more bytes than the most: nothing changed.
	"""
)

tls_settings_set_ocsp_stapling = lib_function (
	"tls_settings_set_ocsp_stapling", [c_void_p, c_bool], None,
	"""Turns on the OCSP stapling, off by default."""
)

tls_settings_set_ocsp_responder = lib_function (
	"tls_settings_set_ocsp_responder", [c_void_p, c_char_p], c_uint8,
	"""Sets the URL of the OCSP responder, instead of the one of the certificate."""
)

tls_settings_set_ktls = lib_function (
	"tls_settings_set_ktls", [c_void_p, c_bool], None,
	"""Turns on kTLS for what is sent (Linux, the module tls), off by default."""
)

tls_settings_set_handshake_timeout_milliseconds = lib_function (
	"tls_settings_set_handshake_timeout_milliseconds", [c_void_p, c_uint], None,
	"""Sets how long a handshake can take."""
)

tls_settings_set_handshake_threads = lib_function (
	"tls_settings_set_handshake_threads", [c_void_p, c_uint], None,
	"""Sets the threads of the handshakes of a cerver that is not a web one."""
)

class TlsCertificate (Structure):
	"""The certificate that a peer presented and that verified (cerver/tls/tls.h)."""

	_fields_ = [
		("subject", c_char_p),
		("issuer", c_char_p),
		("serial", c_char_p),
		("alternative_names", c_char_p),
		("fingerprint", c_char * TLS_CERTIFICATE_FINGERPRINT_SIZE),
		("not_before", c_long),
		("not_after", c_long),
		("pem", c_char_p),
		("provider_certificate", c_void_p)
	]

TlsCertificatePointer: TypeAlias = POINTER (TlsCertificate) # type: ignore

tls_certificate_get_pem = lib_function (
	"tls_certificate_get_pem", [TlsCertificatePointer], c_char_p,
	"""Returns the certificate in PEM, owned by the certificate."""
)

class TlsStats (Structure):
	"""The stats of TLS of a cerver or a client (cerver/tls/tls.h)."""

	_fields_ = [
		("handshakes", c_uint64),
		("resumed", c_uint64),
		("failures", c_uint64 * TLS_FAILURE_COUNT),
		("ktls_send", c_uint64),
		("early_data_accepted", c_uint64),
		("early_data_rejected", c_uint64),
		("reloads", c_uint64),
		("reload_failures", c_uint64),
		("ocsp_refreshes", c_uint64),
		("ocsp_failures", c_uint64),
		("certificate_expiry_seconds", c_int64)
	]

TlsStatsPointer: TypeAlias = POINTER (TlsStats) # type: ignore
