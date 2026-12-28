"""The remote authentication end to end: a cerver whose custom authentication asks another service by HTTP with
http_auth_request () (cerver 2.1b-24), in e2e/authentication.py, and the service, e2e/service.py.

The service answers 200 to its token and 401 to any other one: the cerver answers its route only after a 200, and
a 401 of the service, or a service that is not there, is a 401 of cerver. The tier runs it with threads, where the
request is sent inside the authentication handler, and with event loops, where it waits in the loop of its
connection and its answer is decided in a thread of the pool.

It needs a libcerver built with CURL=1 (the images of the suite build it so): without libcurl,
http_auth_request () rejects every request and the tests are skipped.
"""

import json
import os
import pytest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from e2e.conftest import e2e_raw, output, start, stop, wait_listening

from cerver.lib import lib

pytestmark = [pytest.mark.e2e]

AUTHENTICATION_SCRIPT = Path (__file__).parent / "authentication.py"
SERVICE_SCRIPT = Path (__file__).parent / "service.py"

AUTHENTICATION_PORT = 8093
SERVICE_PORT = 8088

# a port where nothing listens: the service that is down
DOWN_PORT = 8087

# the token and the paths of e2e/service.py and e2e/authentication.py
TOKEN = "Bearer remote-token"
VERIFIED_PATH = "/verified"
REMOTE_URL = "/api/remote/private"
DOWN_URL = "/api/down/private"
IGNORED_URL = "/api/ignored/private"
BROKEN_URL = "/api/broken/private"
TRACED_URL = "/api/traced/private"

# e2e/handler.py: only an event loop leaves a request waiting
HANDLER_VARIABLE = "CERVER_TEST_HANDLER"
HANDLER_EVENTS = "events"

STATUS_OK = b"200"
STATUS_UNAUTHORIZED = b"401"

# the requests of a good token, more than the threads of the cerver: the kept connections to the service are reused
REPEATED_REQUESTS = 8

# a function of libcurl is found in a libcerver that links it
CURL_SYMBOL = "curl_easy_init"

def _curl () -> bool:
	return hasattr (lib, CURL_SYMBOL)

def get (port: int, url: str, authorization: str | None = None, trace: str | None = None) -> bytes:
	headers = f"Authorization: {authorization}\r\n" if (authorization) else ""
	headers += f"traceparent: 00-{trace}-b7ad6b7169203331-01\r\n" if (trace) else ""
	request = f"GET {url} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n{headers}\r\n"

	return e2e_raw (request.encode ("utf-8"), port)

def status (response: bytes) -> bytes:
	return response.split (b" ", 2)[1]

def body (response: bytes) -> bytes:
	return response.split (b"\r\n\r\n", 1)[1]

def verified () -> dict:
	"""The requests that the service verified and the connections that it accepted, this one included."""
	return json.loads (body (get (SERVICE_PORT, VERIFIED_PATH)))

@pytest.fixture (scope="module")
def service ():
	process = start (["python3", "-u", str (SERVICE_SCRIPT), str (SERVICE_PORT)])

	if (not wait_listening (process, SERVICE_PORT)):
		stop (process)
		pytest.fail (f"the service did not listen:\n{output (process)}")

	yield process

	code = stop (process)

	assert code == 0, f"the service exited {code}:\n{output (process)}"

@pytest.fixture (scope="module")
def authentication (service):
	if (not _curl ()):
		pytest.skip ("libcerver is built without CURL=1: http_auth_request () rejects every request")

	process = start ([
		"python3", "-u", str (AUTHENTICATION_SCRIPT), str (AUTHENTICATION_PORT), str (SERVICE_PORT), str (DOWN_PORT)
	])

	if (not wait_listening (process, AUTHENTICATION_PORT)):
		stop (process)
		pytest.fail (f"the server did not listen:\n{output (process)}")

	yield process

	code = stop (process)

	assert code == 0, f"the server exited {code}:\n{output (process)}"

class TestRemoteAuthentication:

	def test_a_good_token_is_authenticated (self, authentication):
		before = verified ()

		response = get (AUTHENTICATION_PORT, REMOTE_URL, TOKEN)

		assert status (response) == STATUS_OK, output (authentication)
		assert json.loads (body (response)) == {"authenticated": True, "trace": None}
		assert verified ()["requests"] == before["requests"] + 1

	def test_a_bad_token_is_rejected (self, authentication):
		before = verified ()

		response = get (AUTHENTICATION_PORT, REMOTE_URL, "Bearer bad-token")

		assert status (response) == STATUS_UNAUTHORIZED, output (authentication)
		assert b"authenticated" not in response
		assert verified ()["requests"] == before["requests"] + 1

	def test_a_request_without_a_token_is_rejected (self, authentication):
		assert status (get (AUTHENTICATION_PORT, REMOTE_URL)) == STATUS_UNAUTHORIZED, output (authentication)

	def test_a_service_that_is_down_rejects (self, authentication):
		response = get (AUTHENTICATION_PORT, DOWN_URL, TOKEN)

		assert status (response) == STATUS_UNAUTHORIZED, output (authentication)
		assert b"authenticated" not in response

	def test_an_answer_that_can_not_be_decided_rejects (self, authentication):
		before = verified ()

		for _ in range (REPEATED_REQUESTS):
			assert status (get (AUTHENTICATION_PORT, REMOTE_URL, TOKEN)) == STATUS_OK, output (authentication)
			assert status (get (AUTHENTICATION_PORT, BROKEN_URL, TOKEN)) == STATUS_UNAUTHORIZED, output (authentication)

		assert verified ()["requests"] == before["requests"] + (REPEATED_REQUESTS * 2)

	# cerver 2.1b-35: the handler has to return the value of http_auth_request ()
	@pytest.mark.skipif (os.environ.get (HANDLER_VARIABLE) != HANDLER_EVENTS, reason="only a request that waits")
	def test_a_handler_that_does_not_return_the_value_rejects (self, authentication):
		before = verified ()

		response = get (AUTHENTICATION_PORT, IGNORED_URL, TOKEN)

		assert status (response) == STATUS_UNAUTHORIZED, output (authentication)
		assert b"authenticated" not in response
		assert verified ()["requests"] == before["requests"]

	# cerver 2.1b-25: a thread keeps its connection to the service, and so does the loop of an event loop
	def test_the_requests_reuse_their_connections (self, authentication):
		before = verified ()

		for _ in range (REPEATED_REQUESTS):
			assert status (get (AUTHENTICATION_PORT, REMOTE_URL, TOKEN)) == STATUS_OK, output (authentication)
			assert status (get (AUTHENTICATION_PORT, REMOTE_URL, "Bearer bad-token")) == STATUS_UNAUTHORIZED

		after = verified ()

		# the connection of verified () is one of them
		assert after["requests"] == before["requests"] + (2 * REPEATED_REQUESTS)
		assert (after["connections"] - before["connections"]) < REPEATED_REQUESTS

	# cerver 2.1b-41: with an event loop, the thread that decides a request that waited does not have its ids in the log
	def test_the_log_of_an_answer_never_has_another_request (self, authentication):
		traces = [f"{number:032x}" for number in range (1, REPEATED_REQUESTS + 1)]

		with ThreadPoolExecutor (REPEATED_REQUESTS) as executor:
			responses = list (executor.map (lambda trace: get (AUTHENTICATION_PORT, TRACED_URL, TOKEN, trace), traces))

		assert [json.loads (body (response))["trace"] for response in responses] == traces, output (authentication)

		authentication.log_file.seek (0)
		lines = authentication.log_file.read ().decode ("utf-8", "replace").splitlines ()

		# the other messages go to the same file in blocks, so one of these can start after a piece of a line
		messages = [json.loads (line[line.rindex ('{"time"'):]) for line in lines if ("The answer arrived:" in line)]

		assert sorted (message["message"].split ()[-1] for message in messages) == traces

		for message in messages:
			own = message["message"].split ()[-1]

			# with an event loop, cerver 2.1b-41 leaves the ids of a request that waited out of the log
			if (os.environ.get (HANDLER_VARIABLE) == HANDLER_EVENTS):
				assert message.get ("trace_id", own) == own

			else:
				assert message["trace_id"] == own
