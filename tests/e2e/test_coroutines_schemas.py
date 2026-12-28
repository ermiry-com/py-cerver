"""The decorators of the schemas and of the signed links over async handlers: one response, completed once."""

import asyncio
import pytest
import time

from cerver.http import HTTP_STATUS_CREATED
from cerver.http import HTTP_STATUS_OK
from cerver.http import HttpResult
from cerver.http import HttpSchema
from cerver.http import SignatureKeys
from cerver.http import coroutines
from cerver.http import field
from cerver.http import http_async
from cerver.http import http_async_stop
from cerver.http import http_body
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_query
from cerver.http import http_response
from cerver.http import http_response_json_send
from cerver.http import http_signed_url
from cerver.http import signed_url
from cerver.testing import HttpTestClient

pytestmark = [pytest.mark.e2e]

SECRET = b"k" * 32

WAIT_SECONDS = 4
SETTLE_SECONDS = 0.05
LINK_SECONDS = 60

keys = SignatureKeys ({"2026-12": SECRET})

class ItemInput (HttpSchema):
	name: str = field (min_len=1, max_len=8)

class ItemsQuery (HttpSchema):
	limit: int = field (default=20, minimum=1, maximum=100)

class Item (HttpSchema):
	name: str
	limit: int

completed = []

receive_complete = coroutines.http_receive_complete

def complete_record (http_receive):
	completed.append (http_receive)
	return receive_complete (http_receive)

def create_service (port: int) -> int:
	service = http_cerver_configuration ("coroutines-schemas", port=port, n_threads=4)
	api = http_group (http_cerver_get (service), "api")

	@api.post ("/items")
	@http_json
	@http_body (ItemInput)
	@http_query (ItemsQuery)
	@http_response (Item, status=HTTP_STATUS_CREATED)
	async def item_create (http_receive, request, body: ItemInput, query: ItemsQuery):
		await asyncio.sleep (0)
		return HttpResult (Item (name=body.name, limit=query.limit), HTTP_STATUS_CREATED)

	@api.get ("/items")
	@http_json
	@http_query (ItemsQuery)
	@http_response (Item)
	async def items_all (http_receive, request, query: ItemsQuery):
		await asyncio.sleep (0)
		return [Item (name="one", limit=query.limit)]

	@api.get ("/reports/file")
	@http_json
	@http_signed_url (keys)
	async def report_file (http_receive, request):
		await asyncio.sleep (0)
		return {"file": True}

	@api.get ("/reports/plain")
	@http_signed_url (keys)
	async def report_plain (http_receive, request):
		await asyncio.sleep (0)
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"plain": True})


	return service

@pytest.fixture (scope="module")
def client ():
	coroutines.http_receive_complete = complete_record

	# the last module stopped it
	http_async.start ()

	with HttpTestClient (create_service) as test_client:
		yield test_client

	assert http_async_stop (WAIT_SECONDS) == 0

	coroutines.http_receive_complete = receive_complete

@pytest.fixture (autouse=True)
def records ():
	http_async.wait (WAIT_SECONDS)
	time.sleep (SETTLE_SECONDS)
	completed.clear ()

def completed_wait (count: int) -> None:
	limit = time.monotonic () + WAIT_SECONDS
	while ((len (completed) < count) and (time.monotonic () < limit)):
		time.sleep (0.01)

	time.sleep (SETTLE_SECONDS)
	assert len (completed) == count

class TestSchemas:

	def test_an_async_handler_gets_its_body_and_its_query (self, client):
		response = client.post ("/api/items?limit=5", json={"name": "chair"})

		assert response.status == 201
		assert response.json () == {"name": "chair", "limit": 5}

		completed_wait (1)

	def test_the_schemas_of_what_a_coroutine_returned_are_dumped (self, client):
		response = client.get ("/api/items")

		assert response.status == 200
		assert response.json () == [{"name": "one", "limit": 20}]

		completed_wait (1)

	def test_the_errors_of_the_schemas_answer_before_the_coroutine (self, client):
		response = client.post ("/api/items?limit=0", json={"name": ""})

		assert response.status == 400
		assert sorted (response.json ()["errors"]) == ["limit", "name"]

		# its request was never deferred
		completed_wait (0)

class TestSignatures:

	@pytest.mark.parametrize ("path, body", [("/api/reports/file", {"file": True}), ("/api/reports/plain", {"plain": True})])
	def test_a_signed_link_runs_its_async_handler (self, client, path, body):
		response = client.get (signed_url (keys, path, expires=LINK_SECONDS))

		assert response.status == 200
		assert response.json () == body

		completed_wait (1)

	@pytest.mark.parametrize ("path", ["/api/reports/file", "/api/reports/plain"])
	def test_a_link_without_its_signature_is_forbidden_once (self, client, path):
		assert client.get (path).status == 403

		completed_wait (0)
