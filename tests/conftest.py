"""The fixtures of the tests: an application that runs in the process of the tests."""

import os

from ctypes import c_int
from ctypes import c_void_p

import pytest

from cerver.http import HttpApp
from cerver.http import bindings
from cerver.lib import lib_function

from shared import BACKEND
from shared import backend_in_use
from shared import free_port

# the cervers that started with the backend of run.sh
checked = {"cervers": 0}

cerver_set_events_backend = lib_function (
	"cerver_set_events_backend", [c_void_p, c_int], None, """Sets how the loops of a cerver wait."""
)

cerver_get_events_backend = lib_function (
	"cerver_get_events_backend", [c_void_p], c_int, """Returns how the loops of a cerver wait."""
)

@pytest.fixture (autouse=True)
def events_backend (monkeypatch):
	"""Sets the backend of every cerver that a test creates, and checks the one that it uses."""
	create = bindings.cerver_create_web
	handle_started = HttpApp.handle_started
	used = []

	def create_with_backend (*args):
		cerver = create (*args)
		cerver_set_events_backend (cerver, BACKEND)

		return cerver

	def handle_started_with_backend (app, data):
		used.append ((cerver_get_events_backend (app.cerver), backend_in_use (os.getpid ())))
		handle_started (app, data)

	if (BACKEND):
		monkeypatch.setattr (bindings, "cerver_create_web", create_with_backend)
		monkeypatch.setattr (HttpApp, "handle_started", handle_started_with_backend)

	yield

	assert (all ((backend == (BACKEND, True)) for backend in used)), used
	checked["cervers"] += len (used)

def pytest_terminal_summary (terminalreporter):
	"""Tells how many cervers used the backend that was asked for."""
	if (BACKEND):
		terminalreporter.write_line (f"backend {BACKEND}: used by {checked['cervers']} cervers of the tests")

@pytest.fixture
def make_app ():
	"""Returns the method that creates an application, that is stopped when the test ends."""
	apps = []

	def make (**settings):
		app = HttpApp (**{"port": free_port (), "threads": 4, "host": "127.0.0.1", "drain_timeout": 10, **settings})
		apps.append (app)

		return app

	yield make

	for app in apps:
		app.stop ()
