"""The listeners of a real cerver that never starts: their ids and their errors."""

import pytest

from cerver import CERVER_LISTENER_MAIN
from cerver import cerver_create_web
from cerver import cerver_get_n_listeners
from cerver import cerver_listener_get_accepted
from cerver import cerver_listener_get_port
from cerver import cerver_teardown
from cerver import listener_add

pytestmark = [pytest.mark.integration]

CERVER_NAME = b"pycerver-listeners-test"
CERVER_PORT = 5996
OTHER_PORT = 5997
CERVER_CONNECTION_QUEUE = 4

UNKNOWN_LISTENER = 8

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

	@pytest.mark.parametrize ("port", [-1, 65536, 70000])
	def test_invalid_port_raises (self, cerver, port):
		with pytest.raises (ValueError):
			listener_add (cerver, port)

		assert cerver_get_n_listeners (cerver) == 1

	def test_listener_that_does_not_exist (self, cerver):
		assert cerver_listener_get_port (cerver, UNKNOWN_LISTENER) == 0
