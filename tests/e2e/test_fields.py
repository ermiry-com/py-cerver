"""The limit of the fields of a request: the ones of its query & the ones of its form."""

import pytest

from cerver.http import HTTP_PAIRS_DEFAULT_MAX
from cerver.http import HTTP_STATUS_BAD_REQUEST
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_pairs_get_max
from cerver.http import http_pairs_set_max
from cerver.http import http_request_body_get_value
from cerver.http import http_request_get_query_value_string
from cerver.http import http_response_json_send
from cerver.testing import HttpTestClient
from cerver.types.string import string_text

pytestmark = [pytest.mark.e2e]

FORM_HEADERS = {"Content-Type": "application/x-www-form-urlencoded"}

# a query with more than the default does not fit in the url, so its limit is a smaller one
SMALL_MAX = 8

calls = []

def create_service (port: int) -> int:
	service = http_cerver_configuration ("fields", port=port, n_threads=2)
	api = http_group (http_cerver_get (service), "api")

	@api.get ("/query")
	def query (http_receive, request):
		calls.append ("query")
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"last": http_request_get_query_value_string (request, "last")})

	@api.post ("/form")
	def form (http_receive, request):
		calls.append ("form")
		value = string_text (http_request_body_get_value (request, b"last"))
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"last": value})

	return service

def fields (count: int) -> str:
	"""Returns a query or a form with a number of fields, the last one is named last."""
	return "&".join (["a=1"] * (count - 1) + ["last=yes"])

class TestFields:

	@pytest.fixture (scope="class")
	def client (self):
		with HttpTestClient (create_service) as test_client:
			yield test_client

	@pytest.fixture (autouse=True)
	def default_max (self):
		calls.clear ()
		yield
		http_pairs_set_max (HTTP_PAIRS_DEFAULT_MAX)

	def test_the_default (self):
		assert http_pairs_get_max () == HTTP_PAIRS_DEFAULT_MAX

	def test_a_form (self, client):
		response = client.post ("/api/form", body=fields (HTTP_PAIRS_DEFAULT_MAX).encode (), headers=FORM_HEADERS)
		assert (response.status, response.json ()) == (HTTP_STATUS_OK, {"last": "yes"})

		response = client.post ("/api/form", body=fields (HTTP_PAIRS_DEFAULT_MAX + 1).encode (), headers=FORM_HEADERS)
		assert response.status == HTTP_STATUS_BAD_REQUEST

		# the handler of the second one did not run
		assert calls == ["form"]

	def test_a_query (self, client):
		http_pairs_set_max (SMALL_MAX)

		response = client.get (f"/api/query?{fields (SMALL_MAX)}")
		assert (response.status, response.json ()) == (HTTP_STATUS_OK, {"last": "yes"})
		assert client.get (f"/api/query?{fields (SMALL_MAX + 1)}").status == HTTP_STATUS_BAD_REQUEST

		assert calls == ["query"]

	def test_without_a_limit (self, client):
		http_pairs_set_max (0)

		response = client.post ("/api/form", body=fields (HTTP_PAIRS_DEFAULT_MAX * 2).encode (), headers=FORM_HEADERS)
		assert (response.status, response.json ()) == (HTTP_STATUS_OK, {"last": "yes"})
