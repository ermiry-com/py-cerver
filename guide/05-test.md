# 5. Test

<!-- guide-needs: mongo pymongo -->

`HttpTestClient` starts your real cerver in a free port, in a thread of the test, and sends it
real requests. **Nothing is simulated:** a request goes through the parser, the limits, the token
and the routes of cerver, so a test fails for the same reasons that production would.

## A service that a test can create

The client needs a function that gets a port and returns the configured cerver **without
starting it.** So the creation of the service is a function, apart from `main ()`. Stop any
service that is still running, and replace `app.py`:

<!-- guide: file app.py -->
```python
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_CREATED, HTTP_STATUS_NOT_FOUND
from cerver.http import HttpError, HttpResult
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_handler, http_json
from cerver.http import http_cerver_set_max_body_size
from cerver.http import http_cerver_set_method_not_allowed, http_cerver_set_not_found_route
from cerver.http import http_request_get_body_json, http_request_get_named_param_string
from cerver.http import validate_body_string

notes = {}

@http_json
def not_found (http_receive, request):
	raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

def register (http_cerver: int) -> None:
	http_cerver_set_not_found_route (http_cerver, http_handler (not_found))
	http_cerver_set_method_not_allowed (http_cerver, True)
	http_cerver_set_max_body_size (http_cerver, 1 << 16)

	api = http_group (http_cerver, "api/notes")

	@api.get ("/:id<int>")
	@http_json
	def note_get (http_receive, request):
		note = notes.get (int (http_request_get_named_param_string (request, "id")))
		if (note is None):
			raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

		return note

	@api.post ("/")
	@http_json
	def note_create (http_receive, request):
		body = http_request_get_body_json (request)
		if (not isinstance (body, dict)):
			raise HttpError (HTTP_STATUS_BAD_REQUEST, {"error": "Bad request!"})

		errors = {}
		title = validate_body_string (body, "title", errors, max_len=128)
		if (errors):
			raise HttpError (HTTP_STATUS_BAD_REQUEST, {"error": "Bad request!", "errors": errors})

		note = {"id": len (notes) + 1, "title": title}
		notes[note["id"]] = note

		return HttpResult (note, HTTP_STATUS_CREATED)

def service_create (port: int = 8080) -> int:
	service = http_cerver_configuration ("notes", port=port)
	register (http_cerver_get (service))

	return service

def main () -> int:
	cerver_init ()

	result = cerver_run (service_create ())

	cerver_end ()

	return result

if (__name__ == "__main__"):
	sys.exit (main ())
```

## Its tests

In the same folder, `test_app.py`:

<!-- guide: file test_app.py -->
```python
import pytest

from cerver.testing import HttpTestClient

from app import service_create

@pytest.fixture (scope="module")
def client ():
	with HttpTestClient (service_create) as test_client:
		yield test_client

def test_note_create (client):
	response = client.post ("/api/notes", json={"title": "first"})

	assert response.status == 201
	assert client.get (f"/api/notes/{response.json ()['id']}").json ()["title"] == "first"

def test_note_without_title (client):
	response = client.post ("/api/notes", json={})

	assert response.status == 400
	assert response.json ()["errors"] == {"title": "Field title is required."}

def test_a_body_that_is_not_an_object (client):
	assert client.post ("/api/notes", json=["first"]).status == 400

def test_note_not_found (client):
	assert client.get ("/api/notes/99").status == 404

def test_an_id_that_is_not_a_number (client):
	assert client.get ("/api/notes/abc").status == 404

def test_a_method_that_a_path_does_not_have (client):
	assert client.delete ("/api/notes/1").status == 405

def test_a_body_over_its_limit (client):
	# only its size is sent: cerver rejects it from the header, before the body arrives
	assert client.post ("/api/notes", headers={"Content-Length": str (1 << 17)}).status == 413
```

<!-- guide: run -->
```bash
pip install -q pytest
pytest -q -p no:cacheprovider test_app.py
```

It ends with `7 passed`. No service has to be running: the client starts its own.

- The client has `get`, `head`, `post`, `put`, `patch`, `delete` and `upload`, with `json=`,
  `body=` and `headers=`. A response has its `status`, its `headers`, `text ()` and `json ()`.
- A request without a response in time is a `TimeoutError`: a handler that hangs fails its test,
  it does not hang the run.
- One client for a module of tests is enough, and it is much faster than one for each test.

## What to test in a service with users

The tests of the complete service are in [`examples/service/tests`](../examples/service/tests). Each
run ends with a line that counts the tests that passed, and lists by its name any one that failed.
The ones of `unit/` have no cerver, and `test_auth.py` does not need a database either:

<!-- guide: run -->
```bash
cd py-cerver/examples/service/tests
pytest -q unit/test_auth.py
```

The ones of `integration/` use the MongoDB of `MONGO_URI`, in a database with a random name that
is dropped at the end:

<!-- guide: run -->
```bash
cd py-cerver/examples/service/tests
MONGO_URI=${MONGO_URI:-mongodb://localhost:27017} SERVICE_TESTS_REQUIRE_MONGO=1 pytest -q
```

What they check is the list of this guide, turned into tests. They are in the files of
`integration/`:

| Rule | Test |
|---|---|
| A password is not saved | `test_user_create` reads the whole document that was saved |
| A login does not tell if an email has an account | `test_login_with_a_wrong_password` compares both answers |
| Only a token of this service is accepted | `test_tokens.py` signs its own: expired, without expiration, for another service, with another key, without a signature |
| Every route of an organization needs a token | `test_every_route_of_an_organization_needs_a_token` |
| Who is not a member gets what a missing organization answers | `test_an_outsider_gets_what_a_missing_organization_answers`, in every route |
| An id of another organization does not open a note | `test_a_note_of_another_organization`, to read it and to delete it |
| Each role does only what it can | `test_a_reader_does_not_write`, `test_a_reader_does_not_delete`, `test_only_an_owner_adds_members`, `test_note_delete_by_its_author_or_an_owner` |
| A removed member loses its access with the token it has | `test_a_removed_member_loses_its_access_with_the_same_token` |
| Every field has a limit, also each item of a list | `test_the_limits_of_a_note`, `test_the_limits_of_an_account`, `test_a_body_over_its_limit` |
| The document of the service is the one of its routes | `test_the_document_of_the_service` |
| A note that is sent twice is created once, and a key is of its caller | `test_a_note_that_is_sent_twice_is_created_once`, `test_a_key_is_of_its_caller`, and `unit/test_once.py` with sixteen threads that reserve the same key |
| Without its database the service says so | `test_the_service_without_its_database` expects 503, not 500 |

**A test of a rule has to fail without the rule.** A test that reads the expiration of a token
passes in a service that never checks it; the one that sends an expired token does not.

**Write the test of who can not, for every route.** The test of who can passes with no permissions
at all; only the other one tells that they exist.

**A run without a database must not be green.** Without MongoDB the integration tests are
skipped, which is comfortable in a laptop and dangerous in a CI: everything passes and nothing was
tested. With `SERVICE_TESTS_REQUIRE_MONGO=1` they fail instead. Set it wherever the result counts.

Next: [deploy it](06-deploy.md).
