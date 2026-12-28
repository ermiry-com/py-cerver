"""Unit tests for cerver.testing: a client releases its cerver one time, also when a signal interrupts it."""

import threading

import pytest

from cerver import testing as testing_module
from cerver.testing import HttpTestClient

pytestmark = [pytest.mark.unit]

CERVER = 1
FIXED_PORT = 7100

@pytest.fixture
def released (monkeypatch):
	"""The cervers that were released; the first release raises, like a SIGINT during its call."""
	cervers = []

	def teardown (cerver):
		cervers.append (cerver)
		if (len (cervers) == 1):
			raise KeyboardInterrupt

	monkeypatch.setattr (testing_module, "cerver_shutdown", lambda cerver: 0)
	monkeypatch.setattr (testing_module, "cerver_teardown", teardown)

	return cervers

def test_a_stop_that_was_interrupted_does_not_release_again (released):
	client = HttpTestClient (lambda port: CERVER)
	client.cerver = CERVER
	client.thread = threading.Thread (target=int)
	client.thread.start ()

	with pytest.raises (KeyboardInterrupt):
		client.stop ()

	client.stop ()
	assert released == [CERVER]

def test_a_cerver_with_a_fixed_port_is_released_once (monkeypatch, released):
	monkeypatch.setattr (testing_module, "cerver_listener_get_port", lambda cerver, listener: FIXED_PORT)

	client = HttpTestClient (lambda port: CERVER)
	with pytest.raises (KeyboardInterrupt):
		client.__enter__ ()

	client.stop ()
	assert released == [CERVER]
