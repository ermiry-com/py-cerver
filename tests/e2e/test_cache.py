"""The memory of the responses (cerver 2.4): a kept answer skips its handler, and nobody gets the one of another scope."""

import asyncio
import gc
import pytest
import threading
import time

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import CERVER_HANDLER_TYPE_THREADS
from cerver.http import HTTP_CACHE_MAX_SECONDS
from cerver.http import HTTP_CACHE_REQUEST_TAGS
from cerver.http import HTTP_ROUTE_AUTH_TYPE_CUSTOM
from cerver.http import HTTP_STATUS_OK
from cerver.http import HttpCache
from cerver.http import HttpCacheKey
from cerver.http import HttpCacheRoute
from cerver.http import HttpCacheScope
from cerver.http import HttpError
from cerver.http import HttpHandler
from cerver.http import HttpResult
from cerver.http import SignatureKeys
from cerver.http import http_async
from cerver.http import http_cache_tag
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_group_create
from cerver.http import http_endpoint_set_cache
from cerver.http import http_group
from cerver.http import http_group_get
from cerver.http import http_handler
from cerver.http import http_json
from cerver.http import http_request_get_custom_header_string
from cerver.http import http_response_json_send
from cerver.http import http_signed_request
from cerver.http import http_signed_url
from cerver.testing import HttpTestClient

from e2e.kept import kept_count
from e2e.kept import kept_wait

pytestmark = [pytest.mark.e2e]

CACHE_NAME = "boards"
CACHE_BYTES = 1 << 20
CACHE_SECONDS = 60

ROUNDS = 40
CLIENTS = 8

ORGANIZATIONS = ("tacos", "coffee")

# what a person can send and can also leave out
PERSON_HEADERS = ("X-User", "X-Language")

# how many times each handler ran, by the name of its route
ran = {}
lock = threading.Lock ()

# the keys that a scope left behind
kept_keys = []

def count (name: str) -> int:
	with lock:
		ran[name] = ran.get (name, 0) + 1
		return ran[name]

def organization_get (request) -> str | None:
	return http_request_get_custom_header_string (request, "X-Organization")

def organization_scope (http_receive, request, key) -> bool:
	key.add (organization_get (request))
	return True

def named_scope (http_receive, request, key) -> bool:
	key.add (organization_get (request))
	for name in PERSON_HEADERS:
		key.add (f"{name}:{http_request_get_custom_header_string (request, name) or ''}")

	return True

def bytes_scope (http_receive, request, key) -> bool:
	key.add ((organization_get (request) or "").encode ("utf-8"))
	return True

def fails_scope (http_receive, request, key) -> bool:
	key.add (organization_get (request))
	raise SystemExit ("the scope")

def type_scope (http_receive, request, key) -> bool:
	key.add ("a part that is fine")

	# the exception of a part does not leave a key without it
	try:
		key.add (42)

	except TypeError:
		pass

	return True

def surrogate_scope (http_receive, request, key) -> bool:
	key.add ("a part that is fine")

	try:
		key.add ("\ud800")

	except UnicodeEncodeError:
		pass

	return True

def none_scope (http_receive, request, key) -> bool:
	key.add ("a part that is fine")
	key.add (None)
	return True

def empty_scope (http_receive, request, key) -> bool:
	key.add ("a part that is fine")
	key.add ("")
	return True

def false_scope (http_receive, request, key) -> bool:
	key.add ("a part that is fine")
	return False

def number_scope (http_receive, request, key):
	key.add ("a part that is fine")
	return 1

def nothing_scope (http_receive, request, key) -> bool:
	# it says that it can use the cache and it does not say for whom: it is not public
	return True

def long_scope (http_receive, request, key) -> bool:
	key.add ("x" * (1 << 11))
	return True

def coroutine_scope (http_receive, request, key):
	async def later ():
		return True

	key.add ("a part that is fine")
	coroutine = later ()
	coroutine.close ()
	return coroutine

def keeps_scope (http_receive, request, key) -> bool:
	key.add ("a part that is fine")
	kept_keys.append (key)
	return True

# the scopes that never keep an answer
REFUSED = {
	"fails": fails_scope, "type": type_scope, "surrogate": surrogate_scope, "none": none_scope, "empty": empty_scope,
	"false": false_scope, "number": number_scope, "nothing": nothing_scope, "long": long_scope,
	"coroutine": coroutine_scope
}

def answers (name: str, *tags: str):
	"""Returns a handler that says who asked and how many times it ran."""
	@http_json
	def handler (http_receive, request):
		http_cache_tag (http_receive, *tags)
		return {"organization": organization_get (request), "count": count (name)}

	return handler

@http_json
async def answers_async (http_receive, request):
	await asyncio.sleep (0)
	http_cache_tag (http_receive, "async")
	return {"organization": organization_get (request), "count": count ("async")}

async def answers_plain (http_receive, request):
	await asyncio.sleep (0)
	http_response_json_send (http_receive, HTTP_STATUS_OK, {"count": count ("plain")})

@http_json
def expires (http_receive, request):
	return HttpResult ({"count": count ("expires")}, headers={"Cache-Control": "max-age=0"})

@http_json
def forbidden (http_receive, request):
	count ("forbidden")
	raise HttpError (403, {"error": "Forbidden!"})

def create_service (handler_type: int, port: int) -> int:
	service = http_cerver_configuration ("cache", port=port, n_threads=4, handler_type=handler_type)
	http_cerver = http_cerver_get (service)

	boards = HttpCache (http_cerver, CACHE_NAME, max_bytes=CACHE_BYTES, header=True)
	create_service.boards = boards

	def kept (scope) -> HttpCacheRoute:
		return boards.route (seconds=CACHE_SECONDS, scope=scope)

	api = http_group (http_cerver, "api")
	api.get ("/boards", cache=kept (organization_scope)) (answers ("boards", "boards"))
	api.get ("/named", cache=kept (named_scope)) (answers ("named"))
	api.get ("/bytes", cache=kept (bytes_scope)) (answers ("bytes"))
	api.get ("/async", cache=kept (organization_scope)) (answers_async)
	api.get ("/plain", cache=kept (organization_scope)) (answers_plain)
	api.get ("/public", cache=kept (HttpCache.PUBLIC)) (answers ("public"))
	api.get ("/credentials", cache=kept (HttpCache.CREDENTIALS)) (answers ("credentials"))
	api.get ("/lambda", cache=kept (lambda http_receive, request, key: key.add (organization_get (request)) is None)) (answers ("lambda"))
	api.get ("/keeps", cache=kept (keeps_scope)) (answers ("keeps"))
	api.get ("/forbidden", cache=kept (organization_scope)) (forbidden)
	api.get ("/expires", cache=kept (organization_scope)) (expires)
	api.get ("/tags", cache=kept (organization_scope)) (answers ("tags", *(f"tag-{index}" for index in range (HTTP_CACHE_REQUEST_TAGS + 1))))
	api.get ("/short", cache=boards.route (seconds=1, scope=organization_scope)) (answers ("short"))

	for name, scope in REFUSED.items ():
		api.get (f"/refused/{name}", cache=kept (scope)) (answers (name))

	return service

@pytest.fixture (scope="module")
def client ():
	# another test of this process could stop the loop, that answers 503 until it is started again
	http_async.start ()

	with HttpTestClient (lambda port: create_service (CERVER_HANDLER_TYPE_EVENTS, port)) as test_client:
		test_client.boards = create_service.boards
		yield test_client

@pytest.fixture (autouse=True)
def records (request):
	ran.clear ()
	kept_keys.clear ()

	if ("client" in request.fixturenames):
		request.getfixturevalue ("client").boards.invalidate_all ()

def ask (client, path: str, organization: str | None = ORGANIZATIONS[0], **headers) -> tuple:
	"""Returns the body of an answer and where it came from."""
	if (organization is not None):
		headers["X-Organization"] = organization

	response = client.get (path, headers=headers)
	assert response.status == 200

	return response.json (), response.headers.get ("x-cache")

def ask_kept (client, path: str, organization: str | None = ORGANIZATIONS[0], **headers) -> tuple:
	"""The same with an answer that has to be kept: the next request comes after it was."""
	before = kept_count (client.cerver, CACHE_NAME)
	answer = ask (client, path, organization, **headers)
	if (answer[1] == "miss"):
		kept_wait (client.cerver, CACHE_NAME, before)

	return answer

class TestKept:

	@pytest.mark.parametrize ("name", ("boards", "bytes", "async", "plain", "public", "credentials", "lambda", "short"))
	def test_the_second_request_gets_the_kept_answer (self, client, name):
		first, first_from = ask_kept (client, f"/api/{name}")
		second, second_from = ask (client, f"/api/{name}")

		assert (first_from, second_from) == ("miss", "hit")
		assert first == second
		assert ran == {name: 1}

	@pytest.mark.parametrize ("name", ("boards", "bytes", "async", "lambda"))
	def test_each_organization_gets_its_own (self, client, name):
		for _ in range (2):
			for organization in ORGANIZATIONS:
				assert ask_kept (client, f"/api/{name}", organization)[0]["organization"] == organization

		assert ran == {name: len (ORGANIZATIONS)}

	def test_a_part_that_did_not_come_is_not_taken_for_another_one (self, client):
		# the same text in one header or in the other, without any of them, and each one again
		requests = [{name: "es"} for name in PERSON_HEADERS] + [{}]

		assert [ask_kept (client, "/api/named", **headers)[0]["count"] for headers in requests * 2] == [1, 2, 3, 1, 2, 3]

	def test_each_credentials_get_their_own (self, client):
		first = ask_kept (client, "/api/credentials", Authorization="one")[0]
		second = ask (client, "/api/credentials", Authorization="two")[0]

		assert (first["count"], second["count"]) == (1, 2)
		assert ask (client, "/api/credentials", Authorization="one")[0] == first

	def test_a_request_with_credentials_does_not_get_the_public_answer (self, client):
		ask_kept (client, "/api/public")
		ask (client, "/api/public", Authorization="one")

		assert ran == {"public": 2}

	def test_another_query_is_another_answer (self, client):
		assert [ask_kept (client, f"/api/boards?page={page}")[0]["count"] for page in (1, 2, 1)] == [1, 2, 1]

	def test_an_error_is_not_kept (self, client):
		statuses = [client.get ("/api/forbidden", headers={"X-Organization": "tacos"}).status for _ in range (2)]

		assert statuses == [403, 403]
		assert ran == {"forbidden": 2}

	def test_an_answer_ends_with_its_time (self, client):
		ask_kept (client, "/api/short")
		time.sleep (1.2)

		assert ask (client, "/api/short") == ({"organization": ORGANIZATIONS[0], "count": 2}, "miss")

	def test_the_scopes_live_after_a_collection (self, client):
		gc.collect ()

		# the memory of the ones that were released would be taken by others
		others = [HttpCacheScope (lambda http_receive, request, key: False) for _ in range (256)]

		for organization in ORGANIZATIONS:
			assert ask (client, "/api/lambda", organization)[0]["organization"] == organization

		assert len (others) == 256

	def test_with_a_thread_for_each_connection_every_request_runs_its_handler (self):
		with HttpTestClient (lambda port: create_service (CERVER_HANDLER_TYPE_THREADS, port)) as threads:
			assert [ask (threads, "/api/boards")[0]["count"] for _ in range (2)] == [1, 2]

class TestRefused:

	@pytest.mark.parametrize ("name", sorted (REFUSED))
	def test_a_scope_that_does_not_say_for_whom_keeps_nothing (self, client, name):
		assert [ask (client, f"/api/refused/{name}")[0]["count"] for _ in range (3)] == [1, 2, 3]

	def test_an_organization_that_did_not_come_keeps_nothing (self, client):
		assert [ask (client, "/api/boards", None)[0]["count"] for _ in range (2)] == [1, 2]

	def test_a_key_is_not_of_its_request_after_its_scope (self, client):
		ask_kept (client, "/api/keeps")

		assert kept_keys and all (key.address is None for key in kept_keys)

		# it adds nothing to the key of another request
		kept_keys[0].add ("late")

		assert ask (client, "/api/keeps")[0]["count"] == 1

	def test_an_answer_that_says_that_it_ended_is_not_kept (self, client):
		assert [ask (client, "/api/expires")[0]["count"] for _ in range (2)] == [1, 2]

	def test_an_answer_with_too_many_tags_is_not_kept (self, client):
		assert [ask (client, "/api/tags")[0]["count"] for _ in range (2)] == [1, 2]

class TestInvalidate:

	def test_a_tag_invalidates_the_answers_that_have_it (self, client):
		ask_kept (client, "/api/boards")
		ask_kept (client, "/api/bytes")

		client.boards.invalidate ("boards")

		assert ask (client, "/api/boards")[0]["count"] == 2
		assert ask (client, "/api/bytes")[0]["count"] == 1

	def test_the_tag_of_an_async_handler (self, client):
		ask_kept (client, "/api/async")
		client.boards.invalidate ("another")
		assert ask (client, "/api/async")[0]["count"] == 1

		client.boards.invalidate ("async")
		assert ask (client, "/api/async")[0]["count"] == 2

class TestTogether:

	@pytest.mark.parametrize ("name", ("boards", "async"))
	def test_nobody_gets_the_answer_of_another_organization (self, client, name):
		wrong = []

		def asks (organization: str) -> None:
			for index in range (ROUNDS):
				answer = ask (client, f"/api/{name}?page={index % 4}", organization)[0]
				if (answer["organization"] != organization):
					wrong.append ((organization, answer))

				if ((index % 8) == 0):
					client.boards.invalidate (name)

		threads = [threading.Thread (target=asks, args=(f"organization-{index % 4}", )) for index in range (CLIENTS)]
		for thread in threads:
			thread.start ()

		for thread in threads:
			thread.join ()

		assert not wrong

		# most of them were kept, so the ones above were tested
		assert ran[name] < CLIENTS * ROUNDS

class TestDeclared:
	"""What is wrong with a cache is an error when the route is declared, or a cerver that does not start."""

	def declare (self, settings, method: str = "get", function=None):
		"""Starts a cerver with one route, settings gets its cache and returns the settings of the route."""
		def create (port: int) -> int:
			service = http_cerver_configuration ("declared", port=port)
			http_cerver = http_cerver_get (service)
			self.boards = HttpCache (http_cerver, CACHE_NAME, max_bytes=CACHE_BYTES)

			api = http_group (http_cerver, "api")
			getattr (api, method) ("/boards", **settings (self.boards)) (function or answers ("declared"))

			return service

		with HttpTestClient (create) as client:
			return client.get ("/api/boards").status

	def test_a_route_with_its_scope_starts (self):
		assert self.declare (lambda boards: {"cache": boards.route (seconds=1, scope=organization_scope)}) == 200

	@pytest.mark.parametrize ("settings, error", (
		# without a scope there is no way to keep a route
		(lambda boards: {"cache": boards.route (seconds=1)}, TypeError),
		(lambda boards: {"cache": boards.route (seconds=1, scope=None)}, TypeError),
		(lambda boards: {"cache": boards.route (seconds=1, scope=True)}, TypeError),
		(lambda boards: {"cache": boards.route (1, organization_scope)}, TypeError),
		(lambda boards: {"cache": boards}, TypeError),
		(lambda boards: {"cache": CACHE_SECONDS}, TypeError),

		# a callback that says yes when it raises
		(lambda boards: {"cache": boards.route (seconds=1, scope=HttpCacheScope (organization_scope))}, TypeError),
		(lambda boards: {"cache": boards.route (seconds=1, scope=answers_plain)}, TypeError),

		(lambda boards: {"cache": boards.route (seconds=0, scope=organization_scope)}, ValueError),
		(lambda boards: {"cache": boards.route (seconds=-1, scope=organization_scope)}, ValueError),
		(lambda boards: {"cache": boards.route (seconds=HTTP_CACHE_MAX_SECONDS + 1, scope=organization_scope)}, ValueError),
		(lambda boards: {"cache": boards.route (seconds=1.5, scope=organization_scope)}, TypeError)
	))
	def test_a_cache_that_is_not_valid_is_an_error (self, settings, error):
		with pytest.raises (error):
			self.declare (settings)

	def test_only_a_get_has_a_cache (self):
		with pytest.raises (ValueError):
			self.declare (lambda boards: {"cache": boards.route (seconds=1, scope=organization_scope)}, "post")

	@pytest.mark.parametrize ("signed", (http_signed_url, http_signed_request))
	def test_a_route_that_checks_a_signature_has_no_cache (self, signed):
		keys = SignatureKeys ({"one": "a secret of the tests of 32 bytes"})

		@http_json
		@signed (keys)
		def handler (http_receive, request):
			return {}

		with pytest.raises (TypeError, match="signature"):
			self.declare (lambda boards: {"cache": boards.route (seconds=1, scope=organization_scope)}, function=handler)

	@pytest.mark.parametrize ("signed", (http_signed_url, http_signed_request))
	def test_a_handler_that_checks_a_signature_has_no_cache (self, signed):
		keys = SignatureKeys ({"one": "a secret of the tests of 32 bytes"})

		@http_json
		@signed (keys)
		def handler (http_receive, request):
			return {}

		with pytest.raises (TypeError, match="signature"):
			self.declare (
				lambda boards: {"cache": boards.route (seconds=1, scope=organization_scope)}, function=http_handler (handler)
			)

	def test_a_handler_of_an_unknown_function_has_no_cache (self):
		with pytest.raises (TypeError, match="http_handler"):
			self.declare (
				lambda boards: {"cache": boards.route (seconds=1, scope=organization_scope)},
				function=HttpHandler (answers ("declared"))
			)

	def test_a_handler_without_a_signature_has_a_cache (self):
		assert self.declare (
			lambda boards: {"cache": boards.route (seconds=1, scope=organization_scope)},
			function=http_handler (answers ("declared"))
		) == 200

	# with an authentication of its own, cerver does not know who asks by the Authorization and the Cookie
	@pytest.mark.parametrize ("scope", (HttpCache.PUBLIC, HttpCache.CREDENTIALS), ids=("public", "credentials"))
	def test_a_scope_of_c_in_a_route_with_its_own_authentication_does_not_start (self, scope):
		with pytest.raises (RuntimeError):
			self.declare (lambda boards: {
				"auth": HTTP_ROUTE_AUTH_TYPE_CUSTOM, "cache": boards.route (seconds=1, scope=scope)
			})

	@pytest.mark.parametrize ("name, max_bytes, error", (
		("", CACHE_BYTES, ValueError), ("x" * 32, CACHE_BYTES, ValueError), (CACHE_NAME, 0, ValueError),
		(CACHE_NAME, -1, ValueError), (CACHE_NAME, 1.5, TypeError)
	))
	def test_a_cache_that_can_not_be_created (self, name, max_bytes, error):
		def create (port: int) -> int:
			service = http_cerver_configuration ("declared", port=port)
			with pytest.raises (error):
				HttpCache (http_cerver_get (service), name, max_bytes=max_bytes)

			return service

		with HttpTestClient (create):
			pass

	def test_the_function_of_c_keeps_nothing_without_a_scope (self):
		errors = []

		def create (port: int) -> int:
			service = http_cerver_configuration ("declared", port=port)
			http_cerver = http_cerver_get (service)
			boards = HttpCache (http_cerver, CACHE_NAME, max_bytes=CACHE_BYTES)

			endpoint = http_group_get (http_cerver_group_create (http_cerver, b"api"), b"/boards", http_handler (answers ("raw")))
			errors.append (http_endpoint_set_cache (endpoint, boards.cache, CACHE_SECONDS, HttpCacheScope ()))

			return service

		with HttpTestClient (create) as client:
			assert [ask (client, "/api/boards")[0]["count"] for _ in range (2)] == [1, 2]

		assert errors == [1]

	def test_a_key_outside_of_a_scope_adds_nothing (self):
		HttpCacheKey (None).add ("part")
