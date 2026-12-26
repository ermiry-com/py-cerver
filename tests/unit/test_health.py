"""Unit tests for WorkerHealth: its two timeouts with a fake clock, and its answers through HTTP."""

import http.client
import json
import pytest
import socket
import threading
from unittest.mock import patch

from cerver.threads import WorkerHealth
from cerver.threads import health as health_module

pytestmark = [pytest.mark.unit]

ADDRESS = "127.0.0.1"

IDLE_TIMEOUT = 60
JOB_TIMEOUT = 600

WAIT_SECONDS = 2

class Clock:

	def __init__ (self):
		self.now = 1000.0

	def monotonic (self) -> float:
		return self.now

@pytest.fixture
def clock ():
	fake = Clock ()
	with patch.object (health_module, "time", fake):
		yield fake

@pytest.fixture
def health (clock):
	worker_health = WorkerHealth (0, IDLE_TIMEOUT, JOB_TIMEOUT)
	worker_health.start ()

	yield worker_health

	worker_health.stop ()

def ask (health, path: str = "/health", method: str = "GET") -> tuple:
	connection = http.client.HTTPConnection (ADDRESS, health.port, timeout=WAIT_SECONDS)
	connection.request (method, path)
	response = connection.getresponse ()
	body = response.read ()
	connection.close ()

	return response.status, json.loads (body) if (body) else None

class TestState:

	def test_an_idle_worker (self, clock, health):
		clock.now += IDLE_TIMEOUT
		assert ask (health) == (200, {"status": "idle", "seconds": 60.0, "limit": IDLE_TIMEOUT, "jobs": 0, "failed": 0})

		clock.now += 1
		assert ask (health)[0] == 503

		health.beat ()
		assert ask (health)[0] == 200

	def test_a_busy_worker (self, clock, health):
		with health.job ("export"):
			assert health.current_job == "export"

			clock.now += JOB_TIMEOUT
			status, state = ask (health)
			assert (status, state["status"], state["limit"]) == (200, "busy", JOB_TIMEOUT)
			assert "export" not in json.dumps (state)

			clock.now += 1
			assert ask (health)[0] == 503

			health.beat ()
			assert ask (health)[0] == 200

		assert health.current_job is None

	def test_a_job_longer_than_the_idle_timeout (self, clock, health):
		with health.job ():
			clock.now += IDLE_TIMEOUT * 4

		status, state = ask (health)
		assert (status, state["status"], state["jobs"], state["failed"]) == (200, "idle", 1, 0)

	def test_a_job_that_fails (self, health):
		with pytest.raises (KeyError):
			with health.job ():
				raise KeyError ("job")

		_, state = ask (health)
		assert (state["status"], state["jobs"], state["failed"]) == ("idle", 1, 1)

class TestServer:

	def test_other_requests (self, health):
		assert ask (health, "/other")[0] == 404
		assert ask (health, method="HEAD") == (200, None)

	def test_a_taken_port (self, health):
		with pytest.raises (OSError):
			WorkerHealth (health.port).start ()

	def test_a_client_that_sends_nothing (self, health):
		with socket.create_connection ((ADDRESS, health.port)):
			assert ask (health)[0] == 200

	def test_the_port_is_free_after_the_stop (self):
		first = WorkerHealth (0)
		first.start ()
		first.stop ()
		first.stop ()

		second = WorkerHealth (first.port)
		second.start ()
		assert ask (second)[0] == 200
		second.stop ()

	def test_the_name_of_the_host_is_not_asked (self):
		with patch.object (socket, "getfqdn", side_effect=AssertionError):
			worker_health = WorkerHealth (0)
			worker_health.start ()
			worker_health.stop ()

	def test_two_workers (self):
		first, second = WorkerHealth (0), WorkerHealth (0)
		first.start ()
		second.start ()

		with first.job ():
			assert ask (first)[1]["status"] == "busy"
			assert ask (second)[1]["status"] == "idle"

		first.stop ()
		second.stop ()

	def test_a_job_inside_of_another (self, health):
		with health.job ("batch"):
			with health.job ("item"):
				assert health.current_job == "item"

			assert health.current_job == "batch"
			assert health.state ()[1]["status"] == "busy"

		assert health.current_job is None
		assert health.state ()[1]["status"] == "idle"
		assert health.n_jobs == 2

	def test_beats_of_many_threads (self, health):
		def work ():
			for _ in range (100):
				with health.job ():
					health.beat ()

		threads = [threading.Thread (target=work) for _ in range (4)]
		for thread in threads:
			thread.start ()
		for thread in threads:
			thread.join ()

		assert health.n_jobs == 400
