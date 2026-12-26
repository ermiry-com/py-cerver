"""The tests of the routes of a service, against its real cerver and without choosing a port.

	pytest examples/testing/test_items.py
"""

import sys
from pathlib import Path

import pytest

sys.path.insert (0, str (Path (__file__).resolve ().parent.parent / "responses"))

from cerver.http import http_cerver_configuration, http_cerver_get
from cerver.testing import HttpTestClient

from results import register

def create_service (port: int) -> int:
	"""Configures the cerver of the service in the port of the test, without starting it."""
	service = http_cerver_configuration ("items", port=port)
	register (http_cerver_get (service))

	return service

@pytest.fixture (scope="module")
def client ():
	with HttpTestClient (create_service) as test_client:
		yield test_client

def test_item_info (client):
	response = client.get ("/api/items/2")

	assert response.status == 200
	assert response.json () == {"id": 2, "name": "lamp"}

def test_item_not_found (client):
	response = client.get ("/api/items/9")

	assert response.status == 404
	assert response.json () == {"error": "Not found!"}

def test_item_create (client):
	response = client.post ("/api/items", json={"name": "chair"})

	assert response.status == 201
	assert client.get (response.headers["Location"]).json ()["name"] == "chair"

def test_item_without_name (client):
	assert client.post ("/api/items", json={}).status == 400

def test_an_error_does_not_say_its_reason (client):
	response = client.get ("/api/broken")

	assert response.status == 500
	assert "division" not in response.text ()
