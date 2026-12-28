"""Integration tests for the lobbies of a game cerver that does not listen: who can create and join one."""

import pytest

from cerver.client import client_connection_create, client_create, client_delete
from cerver.core import cerver_create, cerver_teardown
from cerver.core import Action, CERVER_TYPE_GAME
from cerver.games import lobby_create, lobby_join, lobby_teardown
from cerver.network import PROTOCOL_TCP

pytestmark = [pytest.mark.integration]

CERVER_NAME = b"pycerver-lobbies-test"
CERVER_ADDRESS = b"127.0.0.1"
CERVER_PORT = 5997
CERVER_CONNECTION_QUEUE = 4

MAX_PLAYERS = 4

# None is not a function of C
NO_HANDLER = Action ()

def _client () -> int:
	# the connections of a client tell in which lobby it is
	client = client_create ()
	assert client
	assert client_connection_create (client, CERVER_ADDRESS, CERVER_PORT, PROTOCOL_TCP, False)
	return client

@pytest.fixture
def cerver ():
	cerver = cerver_create (CERVER_TYPE_GAME, CERVER_NAME, CERVER_PORT, PROTOCOL_TCP, False, CERVER_CONNECTION_QUEUE)
	assert cerver

	yield cerver

	assert cerver_teardown (cerver) == 0

# cerver 2.1b-38: before, it got a second lobby
def test_client_of_a_lobby_does_not_create_another_one (cerver):
	owner, guest = _client (), _client ()

	lobby = lobby_create (cerver, owner, True, NO_HANDLER, MAX_PLAYERS)
	assert lobby
	assert lobby_create (cerver, owner, True, NO_HANDLER, MAX_PLAYERS) is None

	assert lobby_join (cerver, guest, lobby) == 0
	assert lobby_join (cerver, guest, lobby) == 1
	assert lobby_create (cerver, guest, True, NO_HANDLER, MAX_PLAYERS) is None

	assert lobby_teardown (None, lobby) == 0

	# out of its lobby it can create one again
	other = lobby_create (cerver, guest, True, NO_HANDLER, MAX_PLAYERS)
	assert other
	assert lobby_teardown (None, other) == 0

	client_delete (owner)
	client_delete (guest)

def test_player_does_not_join_a_second_lobby (cerver):
	owner, guest = _client (), _client ()

	first = lobby_create (cerver, owner, True, NO_HANDLER, MAX_PLAYERS)
	second = lobby_create (cerver, guest, True, NO_HANDLER, MAX_PLAYERS)
	assert first and second

	assert lobby_join (cerver, guest, first) == 1

	assert lobby_teardown (None, second) == 0
	assert lobby_join (cerver, guest, first) == 0
	assert lobby_teardown (None, first) == 0

	client_delete (owner)
	client_delete (guest)
