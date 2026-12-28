"""What the tests share: ports, requests and waits."""

import json
import os
import socket
from http.client import HTTPConnection
from time import monotonic
from time import sleep

WAIT_SECONDS = 10

# the CerverEventsBackend of run.sh: a cerver that can not use it does not start, 0 lets it choose
BACKEND = int (os.environ.get ("BACKEND") or 0)

# the file that a process has open with each backend
BACKEND_FILES = {1: "anon_inode:[io_uring]", 2: "anon_inode:[eventpoll]"}

def backend_in_use (pid):
	"""Returns True when a process has the file of the backend of run.sh, or when it did not ask for one."""
	if (not BACKEND):
		return True

	files = set ()
	for name in os.listdir (f"/proc/{pid}/fd"):
		try:
			files.add (os.readlink (f"/proc/{pid}/fd/{name}"))

		except OSError:
			continue

	return BACKEND_FILES[BACKEND] in files

def free_port ():
	"""Returns a port that nobody uses."""
	with socket.socket () as listener:
		listener.bind (("127.0.0.1", 0))

		return listener.getsockname ()[1]

def fetch (app, path, method="GET", body=None, headers=None):
	"""Makes a request in its own connection, returns its status, its headers and its body."""
	connection = HTTPConnection ("127.0.0.1", app.port, timeout=WAIT_SECONDS)
	try:
		connection.request (method, path, body, headers or {})
		response = connection.getresponse ()

		return response.status, response.headers, response.read ()

	finally:
		connection.close ()

def fetch_json (app, path, method="GET", body=None, headers=None):
	"""Makes a request like fetch (), returns its status and its value."""
	status, _, data = fetch (app, path, method, body, headers)

	return status, json.loads (data)

def wait_until (condition):
	"""Waits until a condition is true, fails after some seconds."""
	until = monotonic () + WAIT_SECONDS
	while (not condition ()):
		assert (monotonic () < until), "the condition was never true"
		sleep (0.01)
