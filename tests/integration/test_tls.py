"""TLS of a real cerver and client (cerver 2.1b-22): the settings are taken by their owner, a cerver
with certificates that do not validate never starts, and a cerver with an event loop has TLS (cerver 2.1b-23).
"""

import ctypes
import pytest

from cerver import cerver_create_web, cerver_teardown, cerver_set_handler_type, cerver_start
from cerver import CERVER_HANDLER_TYPE_EVENTS, CERVER_HANDLER_TYPE_THREADS
from cerver.client import client_create, client_delete
from cerver.http import http_web_socket_client_create, http_web_socket_client_delete
from cerver.http import http_web_socket_client_set_tls, http_web_socket_client_set_url
from cerver.tls import tls_settings_create, tls_settings_delete, tls_settings_add_certificate, tls_settings_set_ca
from cerver.tls import tls_settings_set_alpn, tls_settings_set_client_verify, tls_settings_set_min_version
from cerver.tls import tls_settings_set_early_data, tls_settings_set_ktls
from cerver.tls import cerver_set_tls, cerver_has_tls, cerver_tls_get_stats, cerver_tls_reload
from cerver.tls import client_set_tls, client_tls_get_stats
from cerver.tls import TLS_EARLY_DATA_MAX_SIZE
from cerver.tls import TlsStats, TLS_CLIENT_VERIFY_OPTIONAL, TLS_VERSION_1_3, TLS_FAILURE_COUNT
from cerver.tls import tls_version_to_string, tls_failure_description, TLS_FAILURE_TIMEOUT

pytestmark = [pytest.mark.integration]

CERVER_NAME = b"pycerver-tls-test"
CERVER_PORT = 5998
CERVER_CONNECTION_QUEUE = 4

EARLY_DATA = 1 << 14

def _settings (chain: bytes = b"/nothing/chain.pem", key: bytes = b"/nothing/key.pem"):
	settings = tls_settings_create ()
	assert settings
	assert tls_settings_add_certificate (settings, chain, key) == 0
	return settings

class TestTlsCerver:

	def test_cerver_takes_the_settings (self):
		cerver = cerver_create_web (CERVER_NAME, CERVER_PORT, CERVER_CONNECTION_QUEUE)
		cerver_set_handler_type (cerver, CERVER_HANDLER_TYPE_THREADS)

		settings = _settings ()
		assert tls_settings_set_alpn (settings, b"http/1.1") == 0
		tls_settings_set_client_verify (settings, TLS_CLIENT_VERIFY_OPTIONAL)
		tls_settings_set_min_version (settings, TLS_VERSION_1_3)
		assert tls_settings_set_early_data (settings, EARLY_DATA) == 0
		tls_settings_set_ktls (settings, True)

		assert not cerver_has_tls (cerver)
		assert cerver_set_tls (cerver, settings) == 0
		assert cerver_has_tls (cerver)

		stats = TlsStats ()
		assert cerver_tls_get_stats (cerver, ctypes.byref (stats)) == 0
		assert stats.handshakes == 0
		assert len (stats.failures) == TLS_FAILURE_COUNT

		# a reload of certificates that do not exist keeps the previous ones
		assert cerver_tls_reload (cerver) == 1

		cerver_teardown (cerver)

	# cerver 2.1b-38: a value that is rejected changes nothing
	def test_most_bytes_of_early_data (self):
		settings = _settings ()

		assert tls_settings_set_early_data (settings, TLS_EARLY_DATA_MAX_SIZE) == 0
		assert tls_settings_set_early_data (settings, 0) == 0
		assert tls_settings_set_early_data (settings, TLS_EARLY_DATA_MAX_SIZE + 1) == 1
		assert tls_settings_set_early_data (None, EARLY_DATA) == 1

		tls_settings_delete (settings)

	def test_cerver_without_certificates_never_starts (self):
		cerver = cerver_create_web (CERVER_NAME, CERVER_PORT, CERVER_CONNECTION_QUEUE)
		cerver_set_handler_type (cerver, CERVER_HANDLER_TYPE_THREADS)

		assert cerver_set_tls (cerver, _settings ()) == 0
		assert cerver_start (cerver) == 1

		cerver_teardown (cerver)

	# since cerver 2.1b-23 the event loop runs the handshakes
	def test_cerver_with_an_event_loop_has_tls (self):
		cerver = cerver_create_web (CERVER_NAME, CERVER_PORT, CERVER_CONNECTION_QUEUE)
		cerver_set_handler_type (cerver, CERVER_HANDLER_TYPE_EVENTS)

		assert cerver_set_tls (cerver, _settings ()) == 0
		assert cerver_has_tls (cerver)

		cerver_teardown (cerver)

class TestTlsClients:

	def test_client_takes_the_settings (self):
		client = client_create ()

		settings = tls_settings_create ()
		assert tls_settings_set_ca (settings, b"/nothing/authority.pem", None) == 0
		assert client_set_tls (client, settings) == 0

		stats = TlsStats ()
		assert client_tls_get_stats (client, ctypes.byref (stats)) == 0
		assert stats.handshakes == 0

		client_delete (client)

	def test_web_socket_client_accepts_wss (self):
		client = http_web_socket_client_create ()

		assert http_web_socket_client_set_url (client, b"wss://localhost/socket") == 0
		assert http_web_socket_client_set_tls (client, tls_settings_create ()) == 0

		http_web_socket_client_delete (client)

	def test_strings (self):
		assert tls_version_to_string (TLS_VERSION_1_3) == b"TLS 1.3"
		assert tls_failure_description (TLS_FAILURE_TIMEOUT) == b"The handshake did not end before its deadline"
