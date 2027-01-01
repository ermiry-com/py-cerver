"""Every example of examples/ runs: a web example answers a request and stops with SIGINT,
the worker handles its events, the client gets the answers of its echo server, the long handler
stops when its client leaves, and the WebSocket examples talk with the websockets package and
with the client of cerver.
"""

import hashlib
import json
import os
import pytest
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import http.client

from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

from e2e.conftest import output, start, stop, wait_listening
from e2e.conftest import SERVER_ADDRESS, REQUEST_SECONDS

pytestmark = [pytest.mark.e2e]

PACKAGE_ROOT = Path (__file__).resolve ().parent.parent.parent
EXAMPLES = PACKAGE_ROOT / "examples"

EXAMPLE_PORT = 8097

# the one of the examples that do not start without it
EXAMPLE_TOKEN = "example"
ECHO_PORT = 7097
HEALTH_PORT = 7098

STATUS_OK = 200
STATUS_CREATED = 201
STATUS_ACCEPTED = 202
STATUS_MULTI_STATUS = 207
STATUS_BAD_REQUEST = 400
STATUS_UNAUTHORIZED = 401
STATUS_FORBIDDEN = 403
STATUS_NOT_FOUND = 404
STATUS_METHOD_NOT_ALLOWED = 405
STATUS_TOO_LARGE = 413
STATUS_UPGRADE_REQUIRED = 426
STATUS_SERVICE_UNAVAILABLE = 503

READY_SECONDS = 16
POLL_SECONDS = 0.1
WORKER_SECONDS = 3
CLIENT_SECONDS = 60

# the report of the abandoned example takes 8 seconds, its client leaves after the first step
ABANDONED_STEPS = 64
ABANDONED_STEP_SECONDS = 0.125

# two workers end four reports each second, and the example waits two seconds before it closes its port
ORDERLY_REPORTS = 20
ORDERLY_DELAY_SECONDS = 2

# more than one piece of the body
STREAMING_BODY_SIZE = 1 << 18

# an example, the request that it answers, the body of the request and the status
WEB_EXAMPLES = [
	("basics/quick.py", "GET", "/api/hello/world", None, STATUS_OK),
	("basics/configuration.py", "GET", "/api/status", None, STATUS_OK),
	("basics/observability.py", "POST", "/api/orders", None, STATUS_OK),
	("basics/observability.py", "GET", "/api/broken", None, STATUS_OK),
	("basics/observability.py", "GET", "/api/cerver/metrics", None, STATUS_UNAUTHORIZED),
	("basics/settings.py", "GET", "/api/settings", None, STATUS_OK),
	("basics/static.py", "GET", "/index.html", None, STATUS_OK),
	("basics/version.py", "GET", "/version", None, STATUS_OK),
	("routing/groups.py", "GET", "/api/items/507f1f77bcf86cd799439011", None, STATUS_OK),
	("routing/groups.py", "GET", "/api/files/a/b/c.txt", None, STATUS_OK),
	("routing/listeners.py", "GET", "/api/items", None, STATUS_OK),
	("routing/listeners.py", "GET", "/api/admin/status", None, STATUS_NOT_FOUND),
	("requests/values.py", "GET", "/api/search?page=0", None, STATUS_BAD_REQUEST),
	("requests/values.py", "POST", "/api/orders", {"product": "chair", "quantity": 2, "date": "2026-11-09"}, STATUS_CREATED),
	("requests/proxied.py", "GET", "/api/client", None, STATUS_OK),
	("requests/calls.py", "GET", "/api/report", None, STATUS_OK),
	("requests/schemas.py", "POST", "/api/items", {"name": "chair", "price": 120.5}, STATUS_CREATED),
	("requests/schemas.py", "POST", "/api/items", {"name": "", "price": "120"}, STATUS_BAD_REQUEST),
	("requests/schemas.py", "GET", "/api/openapi.json", None, STATUS_OK),
	("responses/messages.py", "GET", "/api/missing/1", None, 404),
	("responses/transfers.py", "GET", "/api/stream", None, STATUS_OK),
	("responses/results.py", "GET", "/api/items/2", None, STATUS_OK),
	("responses/results.py", "GET", "/api/broken", None, 500),
	("responses/cached.py", "GET", "/api/plans", None, STATUS_OK),
	("responses/cached.py", "GET", "/api/boards", None, STATUS_UNAUTHORIZED),
	("responses/downloads.py", "GET", "/api/visits.csv", None, STATUS_OK),
	("coroutines/quick.py", "GET", "/api/items/42", None, STATUS_OK),
	("coroutines/quick.py", "GET", "/api/items/0", None, STATUS_NOT_FOUND),
	("coroutines/quick.py", "GET", "/api/plain", None, STATUS_OK),
	("coroutines/quick.py", "GET", "/api/blocks", None, STATUS_OK),
	("coroutines/slow.py", "GET", "/api/async", None, STATUS_OK),
	("coroutines/slow.py", "GET", "/api/threads", None, STATUS_OK),
	("coroutines/events.py", "POST", "/api/orders", {"product": "chair"}, STATUS_CREATED),
	("coroutines/events.py", "POST", "/api/orders", {}, STATUS_BAD_REQUEST),
	("coroutines/events.py", "GET", "/api/orders", None, STATUS_OK),
	("responses/downloads.py", "GET", "/api/examples.zip", None, STATUS_OK),
	("workers/health.py", "GET", "/health", None, STATUS_OK),
	("protection/limits.py", "GET", "/api/reports", None, STATUS_OK),
	("protection/overload.py", "GET", "/api/reports", None, STATUS_OK),
	("protection/overload.py", "GET", "/api/reports/async", None, STATUS_SERVICE_UNAVAILABLE),
	("protection/overload.py", "GET", "/ready", None, STATUS_OK),
	("protection/once.py", "POST", "/api/orders", {"product": "chair"}, STATUS_BAD_REQUEST),
	("auth/tokens.py", "GET", "/api/profile", None, STATUS_UNAUTHORIZED),
	("auth/custom.py", "GET", "/api/reports", None, STATUS_UNAUTHORIZED),
	("auth/custom.py", "GET", "/api/reports/cerver/metrics", None, STATUS_UNAUTHORIZED),
	("auth/signatures.py", "GET", "/api/reports/42/link", None, STATUS_OK),
	("auth/signatures.py", "GET", "/api/reports/42/file", None, STATUS_FORBIDDEN),
	("uploads/files.py", "POST", "/api/images", None, STATUS_BAD_REQUEST),
	("middleware/chain.py", "GET", "/api/orders", None, STATUS_OK),
	("workers/handlers.py", "POST", "/api/predict", {"values": [1, 2, 3]}, STATUS_OK),
	("workers/orderly.py", "POST", "/api/reports", {}, STATUS_BAD_REQUEST),
	("workers/manager.py", "POST", "/api/reports", {"name": "monthly"}, STATUS_ACCEPTED),
	("agents/mcp.py", "POST", "/api/mcp", {}, STATUS_UNAUTHORIZED),
	("requests/methods.py", "QUERY", "/api/items", {"name": "chair"}, STATUS_OK),
	("requests/methods.py", "PROPFIND", "/api/files/report.txt", None, STATUS_MULTI_STATUS),
	("requests/methods.py", "MKCOL", "/api/files/archive", None, STATUS_CREATED),
	("requests/methods.py", "DELETE", "/api/items", None, STATUS_METHOD_NOT_ALLOWED),
	("requests/methods.py", "GET", "/api/lenient", None, STATUS_OK),
	("requests/streaming.py", "POST", "/api/digests", {"name": "chair"}, STATUS_OK),
	("requests/abandoned.py", "GET", "/api/stage", None, STATUS_OK),
	("websockets/echo.py", "GET", "/api/connections", None, STATUS_OK),
	("websockets/chat.py", "GET", "/api/rooms/lobby", None, STATUS_OK),
	("websockets/chat.py", "GET", "/ws/chat", None, STATUS_UPGRADE_REQUIRED)
]

def request (method: str, path: str, body: dict | None) -> int:
	connection = http.client.HTTPConnection (SERVER_ADDRESS, EXAMPLE_PORT, timeout=REQUEST_SECONDS)
	connection.request (method, path, body=json.dumps (body).encode ("utf-8") if (body is not None) else None)

	response = connection.getresponse ()
	response.read ()
	connection.close ()

	return response.status

@pytest.mark.parametrize ("example, method, path, body, status", WEB_EXAMPLES)
def test_web_example (example, method, path, body, status):
	process = start ([sys.executable, "-u", str (EXAMPLES / example)], PACKAGE_ROOT, {"PORT": str (EXAMPLE_PORT), "HEALTH_PORT": str (HEALTH_PORT), "TOKEN": EXAMPLE_TOKEN})

	try:
		assert wait_listening (process, EXAMPLE_PORT), output (process)
		assert request (method, path, body) == status, output (process)

	finally:
		code = stop (process)

	assert code == 0, f"{example} exited {code}:\n{output (process)}"

@pytest.mark.parametrize ("size, status", [
	(STREAMING_BODY_SIZE, STATUS_OK),
	(STREAMING_BODY_SIZE + 1, STATUS_TOO_LARGE)
])
def test_streaming_limit (size, status):
	process = start (
		[sys.executable, "-u", str (EXAMPLES / "requests/streaming.py")], PACKAGE_ROOT,
		{"PORT": str (EXAMPLE_PORT), "MAX_BODY_SIZE": str (STREAMING_BODY_SIZE)}
	)

	try:
		assert wait_listening (process, EXAMPLE_PORT), output (process)

		connection = http.client.HTTPConnection (SERVER_ADDRESS, EXAMPLE_PORT, timeout=REQUEST_SECONDS)
		connection.request ("POST", "/api/digests", body=b"x" * size)
		response = connection.getresponse ()
		body = response.read ()
		connection.close ()

		assert response.status == status, output (process)
		if (status == STATUS_OK):
			assert json.loads (body) == {"sha256": hashlib.sha256 (b"x" * size).hexdigest (), "length": size}

	finally:
		code = stop (process)

	assert code == 0, output (process)

@pytest.mark.parametrize ("example, path, series", [
	("auth/custom.py", "/api/reports/cerver/metrics", b"cerver_info"),
	("basics/observability.py", "/api/cerver/metrics", b"orders_total 0")
])
def test_the_metrics_of_an_example_with_its_key (example, path, series):
	process = start ([sys.executable, "-u", str (EXAMPLES / example)], PACKAGE_ROOT, {"PORT": str (EXAMPLE_PORT)})

	try:
		assert wait_listening (process, EXAMPLE_PORT), output (process)

		connection = http.client.HTTPConnection (SERVER_ADDRESS, EXAMPLE_PORT, timeout=REQUEST_SECONDS)
		connection.request ("GET", path, headers={"X-Api-Key": "example-key"})
		response = connection.getresponse ()
		body = response.read ()
		connection.close ()

		assert (response.status, series in body) == (STATUS_OK, True), output (process)

	finally:
		assert stop (process) == 0, output (process)

@pytest.mark.parametrize ("example", ["auth/custom.py", "basics/observability.py"])
def test_an_example_does_not_start_with_an_empty_key (example):
	result = subprocess.run (
		[sys.executable, str (EXAMPLES / example)], cwd=PACKAGE_ROOT,
		env=dict (os.environ, PORT=str (EXAMPLE_PORT), API_KEY=""), capture_output=True, text=True, errors="replace", timeout=READY_SECONDS
	)

	assert (result.returncode, result.stderr) == (1, "API_KEY is missing\n")

def test_tokens_login_and_profile ():
	process = start ([sys.executable, "-u", str (EXAMPLES / "auth" / "tokens.py")], PACKAGE_ROOT, {"PORT": str (EXAMPLE_PORT)})

	try:
		assert wait_listening (process, EXAMPLE_PORT), output (process)

		connection = http.client.HTTPConnection (SERVER_ADDRESS, EXAMPLE_PORT, timeout=REQUEST_SECONDS)
		connection.request ("POST", "/api/login", body=b"{\"username\": \"user\"}")
		token = json.loads (connection.getresponse ().read ())["token"]
		connection.close ()

		connection = http.client.HTTPConnection (SERVER_ADDRESS, EXAMPLE_PORT, timeout=REQUEST_SECONDS)
		connection.request ("GET", "/api/profile", headers={"Authorization": token})
		response = connection.getresponse ()
		profile = json.loads (response.read ())
		connection.close ()

		assert response.status == STATUS_OK
		assert profile["token"]["username"] == "user"

	finally:
		assert stop (process) == 0, output (process)

@pytest.mark.parametrize ("drain_seconds, lost", (("30", False), ("0", True)))
def test_a_service_with_workers_stops_in_order (drain_seconds, lost):
	process = start (
		[sys.executable, "-u", str (EXAMPLES / "workers" / "orderly.py")], PACKAGE_ROOT,
		{"PORT": str (EXAMPLE_PORT), "DRAIN_SECONDS": drain_seconds}
	)

	try:
		assert wait_listening (process, EXAMPLE_PORT), output (process)

		# more than what the workers can end in the delay
		statuses = [request ("POST", "/api/reports", {"name": "monthly"}) for _ in range (ORDERLY_REPORTS)]
		assert statuses == [STATUS_ACCEPTED] * ORDERLY_REPORTS

		assert request ("GET", "/ready", None) == STATUS_OK
		process.send_signal (signal.SIGTERM)
		time.sleep (ORDERLY_DELAY_SECONDS / 4)

		# it says that it leaves, and it still takes work
		assert request ("GET", "/ready", None) == STATUS_SERVICE_UNAVAILABLE, output (process)
		assert request ("POST", "/api/reports", {"name": "last"}) == STATUS_ACCEPTED, output (process)

		assert process.wait (READY_SECONDS) == 0, output (process)

	finally:
		stop (process)

	done, left = output (process).count (" is done"), output (process).count (" did not start")

	assert done + left == ORDERLY_REPORTS + 1, output (process)
	assert (left > 0) == lost, output (process)

def test_the_kept_boards_are_of_their_organization ():
	process = start ([sys.executable, "-u", str (EXAMPLES / "responses" / "cached.py")], PACKAGE_ROOT, {"PORT": str (EXAMPLE_PORT)})

	# an answer is kept after it was sent, and the next request of the same connection comes after that
	connection = http.client.HTTPConnection (SERVER_ADDRESS, EXAMPLE_PORT, timeout=REQUEST_SECONDS)

	def ask (method: str, path: str, token: str | None = None, body: dict | None = None) -> tuple:
		connection.request (method, path, body=json.dumps (body) if (body) else None, headers={"Authorization": token} if (token) else {})
		response = connection.getresponse ()
		data = json.loads (response.read ())

		return data, response.getheader ("X-Cache")

	try:
		assert wait_listening (process, EXAMPLE_PORT), output (process)

		tacos, coffee = [ask ("POST", "/api/login", body={"organization": name})[0]["token"] for name in ("tacos", "coffee")]

		assert ask ("GET", "/api/boards", tacos) == ({"organization": "tacos", "version": 0}, "miss")
		assert ask ("GET", "/api/boards", tacos) == ({"organization": "tacos", "version": 0}, "hit")
		assert ask ("GET", "/api/boards", coffee) == ({"organization": "coffee", "version": 0}, "miss")

		ask ("POST", "/api/boards", tacos)

		assert ask ("GET", "/api/boards", tacos) == ({"organization": "tacos", "version": 1}, "miss")
		assert ask ("GET", "/api/boards", coffee) == ({"organization": "coffee", "version": 0}, "hit")

	finally:
		connection.close ()
		assert stop (process) == 0, output (process)

def test_settings_example_reports_every_wrong_variable_without_its_value ():
	result = subprocess.run (
		[sys.executable, str (EXAMPLES / "basics" / "settings.py")], cwd=PACKAGE_ROOT,
		env=dict (os.environ, PORT="hunter2", DEBUG="maybe", API_KEY="other"), capture_output=True, text=True, errors="replace", timeout=CLIENT_SECONDS
	)

	assert (result.returncode, result.stdout) == (1, "")
	assert result.stderr.splitlines () == ["PORT is not a valid int", "DEBUG is not a valid bool"]

def test_worker_example ():
	process = start ([sys.executable, "-u", str (EXAMPLES / "workers" / "worker.py")], PACKAGE_ROOT)

	time.sleep (WORKER_SECONDS)

	assert stop (process) == 0, output (process)
	assert "Handled event 7" in output (process)

def test_testing_example ():
	result = subprocess.run (
		[sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-c", os.devnull, str (EXAMPLES / "testing" / "test_items.py")],
		cwd=PACKAGE_ROOT, capture_output=True, text=True, errors="replace", timeout=CLIENT_SECONDS
	)

	assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"

@pytest.mark.parametrize ("transport", ["tcp", "udp"])
def test_client_example (transport):
	server = start (
		[sys.executable, "-u", str (EXAMPLES / "client" / "server.py"), transport],
		PACKAGE_ROOT, {"PORT": str (ECHO_PORT)}
	)

	try:
		deadline = time.monotonic () + READY_SECONDS
		while ((time.monotonic () < deadline) and ("receives UDP datagrams" not in output (server)) and ("ready" not in output (server))):
			time.sleep (POLL_SECONDS)

		result = subprocess.run (
			[sys.executable, str (EXAMPLES / "client" / "client.py"), transport, "127.0.0.1"],
			cwd=PACKAGE_ROOT, env=dict (os.environ, PORT=str (ECHO_PORT)),
			capture_output=True, text=True, errors="replace", timeout=CLIENT_SECONDS
		)

		assert result.returncode == 0, f"{result.stdout}\n{result.stderr}\nserver:\n{output (server)}"

	finally:
		assert stop (server) == 0, output (server)

def wait_output (process, text: str) -> bool:
	deadline = time.monotonic () + READY_SECONDS
	while ((time.monotonic () < deadline) and (text not in output (process))):
		time.sleep (POLL_SECONDS)

	return text in output (process)

def test_abandoned_report ():
	process = start (
		[sys.executable, "-u", str (EXAMPLES / "requests" / "abandoned.py")],
		PACKAGE_ROOT, {"PORT": str (EXAMPLE_PORT), "STEPS": str (ABANDONED_STEPS), "STEP_SECONDS": str (ABANDONED_STEP_SECONDS)}
	)

	try:
		assert wait_listening (process, EXAMPLE_PORT), output (process)

		client = socket.create_connection ((SERVER_ADDRESS, EXAMPLE_PORT), timeout=REQUEST_SECONDS)
		client.sendall (b"GET /api/reports/monthly HTTP/1.1\r\nHost: example\r\n\r\n")
		time.sleep (ABANDONED_STEP_SECONDS)
		client.close ()

		assert wait_output (process, "The client of the report monthly is gone"), output (process)

	finally:
		assert stop (process) == 0, output (process)

def test_websocket_echo_and_client ():
	server = start ([sys.executable, "-u", str (EXAMPLES / "websockets" / "echo.py")], PACKAGE_ROOT, {"PORT": str (EXAMPLE_PORT)})

	try:
		assert wait_listening (server, EXAMPLE_PORT), output (server)

		with connect (f"ws://{SERVER_ADDRESS}:{EXAMPLE_PORT}/ws/echo", subprotocols=["echo"], open_timeout=REQUEST_SECONDS) as client:
			assert client.subprotocol == "echo"
			client.send ("hello")
			assert client.recv (timeout=REQUEST_SECONDS) == "hello"

		result = subprocess.run (
			[sys.executable, str (EXAMPLES / "websockets" / "client.py"), f"ws://localhost:{EXAMPLE_PORT}/ws/echo"],
			cwd=PACKAGE_ROOT, capture_output=True, text=True, errors="replace", timeout=CLIENT_SECONDS
		)

		assert result.returncode == 0, f"{result.stdout}\n{result.stderr}\nserver:\n{output (server)}"

	finally:
		assert stop (server) == 0, output (server)

def test_websocket_chat ():
	server = start ([sys.executable, "-u", str (EXAMPLES / "websockets" / "chat.py")], PACKAGE_ROOT, {"PORT": str (EXAMPLE_PORT)})
	url = f"ws://{SERVER_ADDRESS}:{EXAMPLE_PORT}/ws/chat"

	try:
		assert wait_listening (server, EXAMPLE_PORT), output (server)

		with pytest.raises (InvalidStatus) as rejected:
			connect (url, open_timeout=REQUEST_SECONDS)

		assert rejected.value.response.status_code == STATUS_BAD_REQUEST

		with connect (f"{url}?name=ana", open_timeout=REQUEST_SECONDS) as ana:
			assert ana.recv (timeout=REQUEST_SECONDS) == "ana joined lobby"

			with connect (f"{url}?name=luis", open_timeout=REQUEST_SECONDS) as luis:
				assert luis.recv (timeout=REQUEST_SECONDS) == "luis joined lobby"
				assert ana.recv (timeout=REQUEST_SECONDS) == "luis joined lobby"

				ana.send ("hola")
				assert ana.recv (timeout=REQUEST_SECONDS) == "ana: hola"
				assert luis.recv (timeout=REQUEST_SECONDS) == "ana: hola"

				luis.send ("/join kitchen")
				assert ana.recv (timeout=REQUEST_SECONDS) == "luis left to kitchen"
				assert luis.recv (timeout=REQUEST_SECONDS) == "luis joined kitchen"

				ana.send ("alone")
				assert ana.recv (timeout=REQUEST_SECONDS) == "ana: alone"

	finally:
		assert stop (server) == 0, output (server)
