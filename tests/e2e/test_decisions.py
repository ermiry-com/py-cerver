"""What decides if a request is let in says no when it fails: middlewares, authentications and validators."""

import re
from concurrent.futures import Future
from ctypes import c_char_p, c_size_t, c_void_p

import pytest

from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_set_handler_type
from cerver import callbacks as callbacks_module
from cerver.callbacks import callback_wrap
from cerver.client.files import ClientFileUploadHandler
from cerver.core.cerver import Delegate
from cerver.core.cerver import SessionIdGenerator
from cerver.core.connections import ConnectionCustomReceive
from cerver.core.files import FileUploadHandler
from cerver.games.games import Comparator
from cerver.http import HTTP_AUTHENTICATION_PENDING
from cerver.http import decorators
from cerver.http import HTTP_MIDDLEWARE_RESULT_CONTINUE
from cerver.http import HTTP_MIDDLEWARE_RESULT_STOP
from cerver.http import HTTP_ROUTE_AUTH_TYPE_CUSTOM
from cerver.http import HTTP_STATUS_FORBIDDEN
from cerver.http import HTTP_STATUS_INTERNAL_SERVER_ERROR
from cerver.http import HTTP_STATUS_NOT_FOUND
from cerver.http import HTTP_STATUS_OK
from cerver.http import HTTP_STATUS_UNAUTHORIZED
from cerver.http import HttpAuthResponseHandler
from cerver.http import HttpAuthenticationHandler
from cerver.http import HttpBeforeMiddleware
from cerver.http import HttpDecodeData
from cerver.http import HttpGroup
from cerver.http import HttpIdempotency
from cerver.http import HttpIdempotencyMemoryStore
from cerver.http import HttpJson
from cerver.http import HttpLimiterKey
from cerver.http import HttpParamValidate
from cerver.http import http_before_middleware
from cerver.http import http_cerver_add_before
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_register_param_validator
from cerver.http import http_cerver_set_http2
from cerver.http import http_cerver_set_not_found_handler
from cerver.http import http_cerver_static_path_add
from cerver.http import http_endpoint_configure
from cerver.http import http_group
from cerver.http import http_group_add_before
from cerver.http import http_group_set_auth
from cerver.http import http_group_set_authentication_handler
from cerver.http import http_json
from cerver.http import http_param_value
from cerver.http import http_limiter_key
from cerver.http import http_request_get_custom_header_string
from cerver.http import http_response_json_send
from cerver.http import http_static_path_set_auth
from cerver.http import http_static_path_set_authentication_handler
from cerver.http.websockets import HttpWebSocketOnUpgrade
from cerver.testing import HttpTestClient

from handler import handler_type
from test_http2_server import Http2Client

FAIL_HEADER = "X-Fail"
WHERE_HEADER = "X-Where"

SECRET = "the password of the database"
FILENAME = "private.txt"

# the memory of a callback changes between requests, one that is right is not enough
REPETITIONS = 20

# what a function that decides does wrong
FAILURES = ("raises", "exits", "text")

REJECTIONS = (*FAILURES, "false")

# like the False of NumPy 1, that is not a bool of Python and is read as a 0
NUMPY_FALSE = type ("bool_", (), {"__index__": lambda self: 0}) ()

PLACES = ("cerver", "group", "endpoint")

# the callbacks that take any true value as a yes
TRUTH_CALLBACKS = (HttpParamValidate, HttpWebSocketOnUpgrade)

ran = []

def fails (kind: str | None, right):
	"""Does what a header asks for, or returns what lets the request in."""
	result = right

	if (kind == "raises"):
		raise RuntimeError (SECRET)

	if (kind == "exits"):
		raise SystemExit (0)

	if (kind == "text"):
		result = "yes"

	if (kind == "false"):
		result = False

	return result

def before_at (place: str):
	"""A middleware that only fails where the request says."""
	def middleware (http_receive, request):
		here = (http_request_get_custom_header_string (request, WHERE_HEADER) == place)
		kind = http_request_get_custom_header_string (request, FAIL_HEADER) if (here) else None

		return fails (kind, HTTP_MIDDLEWARE_RESULT_CONTINUE)

	return middleware

def authenticate (http_receive, request):
	return fails (http_request_get_custom_header_string (request, FAIL_HEADER), 0)

def validate (value, length):
	return fails (None if (http_param_value (value, length) == b"right") else "raises", True)

def create_service (port: int, files: str) -> int:
	service = http_cerver_configuration ("decisions", port=port)
	cerver_set_handler_type (service, handler_type ())
	http_cerver = http_cerver_get (service)
	http_cerver_set_http2 (http_cerver, True)
	http_cerver_set_not_found_handler (http_cerver)

	static = http_cerver_static_path_add (http_cerver, files.encode ("utf-8"))
	http_static_path_set_auth (static, HTTP_ROUTE_AUTH_TYPE_CUSTOM)
	http_static_path_set_authentication_handler (static, callback_wrap (authenticate, HttpAuthenticationHandler))

	http_cerver_register_param_validator (http_cerver, b"fails", callback_wrap (validate, HttpParamValidate))

	http_cerver_add_before (http_cerver, http_before_middleware (before_at ("cerver")))

	api = http_group (http_cerver, "api")
	api.before (before_at ("group"))

	once = HttpJson (once=HttpIdempotency (HttpIdempotencyMemoryStore (), scope=lambda request: "ana"))

	@api.post ("/items", before=(before_at ("endpoint"), ))
	@once
	def create (http_receive, request):
		ran.append ("items")
		return {"run": len (ran)}

	wrapped = http_group (http_cerver, "api/wrapped")
	http_group_add_before (wrapped.group, callback_wrap (before_at ("wrapped"), HttpBeforeMiddleware))

	@wrapped.get ("/")
	@http_json
	def wrapped_info (http_receive, request):
		ran.append ("wrapped")
		return {}

	def answers (http_receive, request):
		http_response_json_send (http_receive, HTTP_STATUS_FORBIDDEN, {"error": "No permission!"})

	@api.get ("/answered", before=(answers, ))
	@http_json
	def answered (http_receive, request):
		ran.append ("answered")
		return {}

	# None is what a function without a return gives, it lets the request continue
	@api.get ("/nothing", before=(lambda http_receive, request: None, ))
	@http_json
	def nothing (http_receive, request):
		return {}

	@api.get ("/params/:id<fails>")
	@http_json
	def params (http_receive, request):
		ran.append ("params")
		return {}

	private = http_group (http_cerver, "private")
	http_group_set_auth (private.group, HTTP_ROUTE_AUTH_TYPE_CUSTOM)
	http_group_set_authentication_handler (private.group, callback_wrap (authenticate, HttpAuthenticationHandler))

	@private.get ("/data")
	@http_json
	def data (http_receive, request):
		ran.append ("private")
		return {}

	return service

@pytest.fixture (scope="module")
def client (tmp_path_factory):
	files = tmp_path_factory.mktemp ("files")
	(files / FILENAME).write_text (SECRET)

	# the log of cerver writes nothing before it
	cerver_init ()

	with HttpTestClient (lambda port: create_service (port, str (files))) as test_client:
		yield test_client

	cerver_end ()

@pytest.fixture (autouse=True)
def clean ():
	ran.clear ()

@pytest.mark.parametrize ("kind", FAILURES)
@pytest.mark.parametrize ("place", PLACES)
def test_a_middleware_that_fails_does_not_let_the_request_in (client, place, kind):
	key = {"Idempotency-Key": f"{place}-{kind}"}

	response = client.post ("/api/items", json={}, headers={**key, WHERE_HEADER: place, FAIL_HEADER: kind})
	assert response.status == HTTP_STATUS_INTERNAL_SERVER_ERROR
	assert response.json () == {"error": "Internal error!"}
	assert ran == []

	# its key was not used
	assert client.post ("/api/items", json={}, headers=key).json () == {"run": 1}

def test_a_middleware_that_answered_and_did_not_say_it_stops_the_request (client):
	assert client.get ("/api/answered").status == HTTP_STATUS_FORBIDDEN
	assert ran == []

def test_a_middleware_that_returns_nothing_continues (client):
	assert client.get ("/api/nothing").status == HTTP_STATUS_OK

@pytest.mark.parametrize ("kind", REJECTIONS)
def test_an_authentication_that_fails_rejects_the_request (client, kind):
	assert client.get ("/private/data", headers={FAIL_HEADER: kind}).status == HTTP_STATUS_UNAUTHORIZED
	assert ran == []

	assert client.get ("/private/data").status == HTTP_STATUS_OK

@pytest.mark.parametrize ("kind", FAILURES)
def test_an_authentication_that_fails_does_not_serve_a_file (client, kind):
	for _ in range (REPETITIONS):
		assert client.get (f"/{FILENAME}").body == SECRET.encode ("utf-8")
		assert client.get (f"/{FILENAME}", headers={FAIL_HEADER: kind}).status == HTTP_STATUS_UNAUTHORIZED

def test_a_validator_that_fails_does_not_take_the_value (client):
	for _ in range (REPETITIONS):
		assert client.get ("/api/params/right").status == HTTP_STATUS_OK
		assert client.get ("/api/params/wrong").status == HTTP_STATUS_NOT_FOUND

	assert len (ran) == REPETITIONS

@pytest.mark.parametrize ("kind", FAILURES)
@pytest.mark.parametrize ("method, path, status", [
	("POST", "/api/items", HTTP_STATUS_INTERNAL_SERVER_ERROR),
	("GET", "/private/data", HTTP_STATUS_UNAUTHORIZED), ("GET", f"/{FILENAME}", HTTP_STATUS_UNAUTHORIZED)
])
def test_what_fails_does_not_let_a_stream_of_http2_in (client, method, path, status, kind):
	connection = Http2Client (client.port)
	try:
		body = b"{}" if (method == "POST") else None
		for place in PLACES:
			headers = [(FAIL_HEADER.lower (), kind), (WHERE_HEADER.lower (), place), ("idempotency-key", f"h2-{place}-{kind}")]
			stream = connection.request (method, path, body, headers)
			assert int (connection.wait ()[stream].status) == status

		assert ran == []

	finally:
		connection.close ()

@pytest.mark.parametrize ("kind", [*FAILURES, "log"])
@pytest.mark.parametrize ("callback_type, arguments, no", [
	(Delegate, 1, 1), (HttpAuthenticationHandler, 2, 1), (HttpParamValidate, 2, False), (ConnectionCustomReceive, 3, 1),
	(FileUploadHandler, 7, 1), (ClientFileUploadHandler, 6, 1), (HttpBeforeMiddleware, 2, HTTP_MIDDLEWARE_RESULT_STOP),
	(HttpDecodeData, 1, None), (SessionIdGenerator, 1, None), (HttpAuthResponseHandler, 4, 1), (HttpWebSocketOnUpgrade, 3, False),
	(HttpLimiterKey, 3, 0)
], ids=lambda value: getattr (value, "__name__", None))
def test_a_callback_that_fails_says_no (monkeypatch, callback_type, arguments, no, kind):
	if ((kind == "text") and (callback_type in (HttpParamValidate, HttpWebSocketOnUpgrade))):
		pytest.skip ("any true value is a yes of a validator and of an upgrade")

	# also when what writes the failure fails
	if (kind == "log"):
		monkeypatch.setattr (callbacks_module, "cerver_log_error", lambda message: fails ("raises", None))
		kind = "raises"

	callback = callback_wrap (lambda *values: fails (kind, 0), callback_type)
	arguments = [0 if (type_ in (c_void_p, c_char_p, c_size_t)) else None for type_ in callback_type._argtypes_]

	for _ in range (200):
		assert callback (*arguments) == no

@pytest.mark.parametrize ("result, status", [(0, 0), (1, 1), (256, 1), (2 ** 32, 1), (2 ** 64, 1), (-1, 1), (None, 1), (False, 1), (True, 1), (NUMPY_FALSE, 1)])
@pytest.mark.parametrize ("callback_type", [Delegate, HttpAuthenticationHandler, HttpAuthResponseHandler])
def test_only_a_zero_accepts (callback_type, result, status):
	callback = callback_wrap (lambda *values: result, callback_type)
	arguments = [0 if (type_ is c_void_p) else None for type_ in callback_type._argtypes_]

	for _ in range (50):
		assert callback (*arguments) == status

def test_an_authentication_that_waits_for_another_service_is_not_decided ():
	callback = callback_wrap (lambda *values: HTTP_AUTHENTICATION_PENDING, HttpAuthenticationHandler)

	assert callback (0, 0) == HTTP_AUTHENTICATION_PENDING

	# only the authentication handler can wait
	assert callback_wrap (lambda *values: HTTP_AUTHENTICATION_PENDING, Delegate) (0) == 1

class Integer:
	"""A number that is not an int, like the ones of NumPy."""

	def __init__ (self, value: int):
		self.value = value

	def __index__ (self) -> int:
		return self.value

@pytest.mark.parametrize ("value, status", [(0, 0), (1, 1), (256, 1)])
def test_a_number_of_another_type_is_a_number (value, status):
	assert callback_wrap (lambda *values: Integer (value), HttpAuthenticationHandler) (0, 0) == status

def test_the_key_of_a_limiter_that_fails_does_not_limit ():
	callback = callback_wrap (lambda *values: fails ("raises", 1), HttpLimiterKey)

	assert [callback (0, 0, 0) for _ in range (REPETITIONS)] == [0] * REPETITIONS

@pytest.mark.parametrize ("result, valid", [(True, True), (re.match ("a", "a"), True), (None, False), (0, False)])
def test_a_validator_takes_any_true_value (result, valid):
	assert callback_wrap (lambda value, length: result, HttpParamValidate) (0, 0) is valid

def generator_result ():
	yield False

async def async_generator_result ():
	yield False

@pytest.mark.parametrize ("function", [generator_result, async_generator_result, Future, lambda: map (bool, [False])])
@pytest.mark.parametrize ("callback_type", TRUTH_CALLBACKS)
def test_a_function_that_did_not_run_yet_is_a_no (callback_type, function):
	callback = callback_wrap (lambda *values: function (), callback_type)
	arguments = [0 if (type_ in (c_void_p, c_size_t)) else None for type_ in callback_type._argtypes_]

	assert callback (*arguments) is False

def test_a_middleware_without_a_result_continues_and_its_type_is_its_own ():
	assert callback_wrap (lambda *values: None, HttpBeforeMiddleware) (0, 0) == HTTP_MIDDLEWARE_RESULT_CONTINUE
	assert HttpBeforeMiddleware is not Comparator

@pytest.mark.parametrize ("kind", FAILURES)
def test_a_middleware_of_callback_wrap_that_fails_stops_the_request (client, kind):
	response = client.get ("/api/wrapped", headers={FAIL_HEADER: kind, WHERE_HEADER: "wrapped"})
	assert response.status == HTTP_STATUS_INTERNAL_SERVER_ERROR
	assert ran == []

	assert client.get ("/api/wrapped").status == HTTP_STATUS_OK

def test_the_log_has_the_type_of_the_exception_and_not_its_text (client, capfd):
	client.post ("/api/items", json={}, headers={"Idempotency-Key": "log", WHERE_HEADER: "group", FAIL_HEADER: "raises"})
	client.get ("/private/data", headers={FAIL_HEADER: "raises"})

	written = "".join (capfd.readouterr ())
	assert SECRET not in written
	assert written.count ("RuntimeError") == 2

class Number:
	"""A number of another library, like the ones of NumPy."""

	def __init__ (self, value: int):
		self.value = value

	def __index__ (self) -> int:
		return self.value

def test_a_number_of_another_library_is_a_number ():
	accept = callback_wrap (lambda *values: Number (0), HttpAuthenticationHandler)
	reject = callback_wrap (lambda *values: Number (1), HttpAuthenticationHandler)
	stop = callback_wrap (lambda *values: Number (HTTP_MIDDLEWARE_RESULT_STOP), HttpBeforeMiddleware)

	assert (accept (0, 0), reject (0, 0), stop (0, 0)) == (0, 1, HTTP_MIDDLEWARE_RESULT_STOP)

def test_the_key_of_a_limiter_that_fails_has_no_length_and_its_text_is_not_in_the_log (monkeypatch):
	written = []
	monkeypatch.setattr (callbacks_module, "cerver_log_error", written.append)

	key = http_limiter_key (lambda http_receive, request: fails ("raises", None))
	for _ in range (50):
		assert key (0, 0, 0) == 0

	assert ("RuntimeError" in written[0]) and (SECRET not in written[0])

@pytest.mark.parametrize ("name, add", [
	("http_group_add_before", lambda group: group.before (before_at ("group"))),
	("http_group_add_after", lambda group: group.after (lambda http_receive, request: None)),
	("http_endpoint_add_before", lambda group: http_endpoint_configure (0, before=(before_at ("group"), ))),
	("http_endpoint_add_after", lambda group: http_endpoint_configure (0, after=(lambda http_receive, request: None, )))
])
def test_a_middleware_that_was_not_added_is_an_error (monkeypatch, name, add):
	monkeypatch.setattr (decorators, name, lambda owner, middleware: 1)

	with pytest.raises (RuntimeError, match="not added"):
		add (HttpGroup (1, None, ""))
