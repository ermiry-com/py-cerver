"""The listeners of a real cerver that never starts: their ids, their errors and what each one does with TLS."""

import ctypes
import pytest

from cerver import CERVER_LISTENER_MAIN
from cerver import cerver_create_web
from cerver import cerver_get_n_listeners
from cerver import cerver_listener_get_accepted
from cerver import cerver_listener_get_port
from cerver import cerver_teardown
from cerver import connection_get_listener
from cerver import listener_add
from cerver.tls import TlsStats
from cerver.tls import cerver_has_tls
from cerver.tls import cerver_listener_disable_tls
from cerver.tls import cerver_listener_has_tls
from cerver.tls import cerver_listener_set_tls
from cerver.tls import cerver_listener_tls_get_stats
from cerver.tls import cerver_listener_tls_set_reload_signal
from cerver.tls import cerver_listener_tls_set_reload_watch
from cerver.tls import cerver_set_tls
from cerver.tls import tls_settings_add_certificate
from cerver.tls import tls_settings_create

pytestmark = [pytest.mark.integration]

CERVER_NAME = b"pycerver-listeners-test"
CERVER_PORT = 5996
OTHER_PORT = 5997
CERVER_CONNECTION_QUEUE = 4

UNKNOWN_LISTENER = 8

ANY_PORT = 0

NO_SIGNAL = 0
DEFAULT_DEBOUNCE = 0

def _settings ():
	settings = tls_settings_create ()
	assert tls_settings_add_certificate (settings, b"/nothing/chain.pem", b"/nothing/key.pem") == 0
	return settings

@pytest.fixture
def cerver ():
	result = cerver_create_web (CERVER_NAME, CERVER_PORT, CERVER_CONNECTION_QUEUE)
	yield result
	cerver_teardown (result)

class TestListeners:

	def test_a_cerver_has_its_main_listener (self, cerver):
		assert cerver_get_n_listeners (cerver) == 1
		assert cerver_listener_get_port (cerver, CERVER_LISTENER_MAIN) == CERVER_PORT

	@pytest.mark.parametrize ("address", [None, "127.0.0.1", b"::1"])
	def test_listener_that_is_added (self, cerver, address):
		listener = listener_add (cerver, OTHER_PORT, address)

		assert listener != CERVER_LISTENER_MAIN
		assert cerver_get_n_listeners (cerver) == 2
		assert cerver_listener_get_port (cerver, listener) == OTHER_PORT
		assert cerver_listener_get_accepted (cerver, listener) == 0

	def test_invalid_address_raises (self, cerver):
		with pytest.raises (ValueError):
			listener_add (cerver, OTHER_PORT, "not-an-address")

		assert cerver_get_n_listeners (cerver) == 1

	@pytest.mark.parametrize ("port", [-1, 65536])
	def test_port_out_of_range_raises (self, cerver, port):
		with pytest.raises (ValueError):
			listener_add (cerver, port)

		assert cerver_get_n_listeners (cerver) == 1

	def test_any_free_port_is_not_known_before_the_start (self, cerver):
		assert cerver_listener_get_port (cerver, listener_add (cerver, ANY_PORT)) == ANY_PORT

	def test_no_connection_is_of_the_main_listener (self):
		assert connection_get_listener (None) == CERVER_LISTENER_MAIN

	def test_listener_that_does_not_exist (self, cerver):
		assert cerver_listener_get_port (cerver, UNKNOWN_LISTENER) == 0

class TestTlsOfListeners:

	def test_listener_uses_the_tls_of_its_cerver (self, cerver):
		listener = listener_add (cerver, OTHER_PORT)
		assert not cerver_listener_has_tls (cerver, listener)

		assert cerver_set_tls (cerver, _settings ()) == 0
		assert cerver_listener_has_tls (cerver, CERVER_LISTENER_MAIN)
		assert cerver_listener_has_tls (cerver, listener)

	def test_listener_without_the_tls_of_its_cerver (self, cerver):
		listener = listener_add (cerver, OTHER_PORT)

		assert cerver_set_tls (cerver, _settings ()) == 0
		assert cerver_listener_disable_tls (cerver, listener) == 0

		assert cerver_has_tls (cerver)
		assert not cerver_listener_has_tls (cerver, listener)

	def test_listener_with_its_own_tls (self, cerver):
		listener = listener_add (cerver, OTHER_PORT)

		assert cerver_listener_set_tls (cerver, listener, _settings ()) == 0
		assert cerver_listener_has_tls (cerver, listener)
		assert not cerver_listener_has_tls (cerver, CERVER_LISTENER_MAIN)

		stats = TlsStats ()
		assert cerver_listener_tls_get_stats (cerver, listener, ctypes.byref (stats)) == 0
		assert stats.handshakes == 0

		assert cerver_listener_tls_set_reload_signal (cerver, listener, NO_SIGNAL) == 0
		assert cerver_listener_tls_set_reload_watch (cerver, listener, False, DEFAULT_DEBOUNCE) == 0

	def test_reload_needs_a_tls_of_the_listener (self, cerver):
		listener = listener_add (cerver, OTHER_PORT)

		assert cerver_listener_tls_set_reload_signal (cerver, listener, NO_SIGNAL) == 1
		assert cerver_listener_tls_set_reload_watch (cerver, listener, False, DEFAULT_DEBOUNCE) == 1

	def test_listener_that_does_not_exist (self, cerver):
		assert cerver_listener_set_tls (cerver, UNKNOWN_LISTENER, _settings ()) == 1
		assert cerver_listener_disable_tls (cerver, UNKNOWN_LISTENER) == 1
