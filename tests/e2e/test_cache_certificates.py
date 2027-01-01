"""The memory of the responses with clients that say who they are with a certificate of TLS (mTLS).

The certificate is not in the headers of a request, so the scopes of cerver that look at them can not tell two clients
apart. What these tests pin: they keep nothing for who presents one, and a kept answer is only of its client. Also when
the certificate comes from a session of TLS that is resumed, or in a stream of HTTP/2.
"""

import h2.config
import h2.connection
import h2.events
import hashlib
import http.client
import json
import pytest
import socket
import ssl
import threading

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver.http import HTTP_CLIENT_CERTIFICATE_REQUIRED
from cerver.http import HttpCache
from cerver.http import http_cache_tag
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_cerver_group_create
from cerver.http import http_cerver_set_http2
from cerver.http import http_endpoint_set_cache
from cerver.http import http_endpoint_set_client_certificate
from cerver.http import http_group
from cerver.http import http_group_get
from cerver.http import http_handler
from cerver.http import http_json
from cerver.http import http_request_get_client_certificate
from cerver.testing import HttpTestClient
from cerver.tls import TLS_CLIENT_VERIFY_OPTIONAL
from cerver.tls import cerver_set_tls
from cerver.tls import cerver_tls_reload
from cerver.tls import tls_settings_add_certificate
from cerver.tls import tls_settings_create
from cerver.tls import tls_settings_set_alpn
from cerver.tls import tls_settings_set_ca
from cerver.tls import tls_settings_set_client_verify

from e2e.conftest import SERVER_ADDRESS
from e2e.conftest import certificate_create
from e2e.kept import kept_count
from e2e.kept import kept_wait

pytestmark = [pytest.mark.e2e]

CACHE_NAME = "certificates"
CACHE_BYTES = 1 << 20
CACHE_SECONDS = 60

REQUEST_SECONDS = 16
RESPONSE_SIZE = 1 << 16

HTTP1 = "http/1.1"
HTTP2 = "h2"
PROTOCOLS = (HTTP1, HTTP2)

# who asks, by the folder of its certificate; None presents none
CLIENTS = ("tacos", "coffee")
NOBODY = None

ROUNDS = 24

# the scopes of cerver, by the name of their route
SCOPES = {"public": HttpCache.PUBLIC, "credentials": HttpCache.CREDENTIALS}

ran = {}
lock = threading.Lock ()

def fingerprint_get (request) -> str | None:
	"""Returns the fingerprint of the certificate of who asks, None without one."""
	certificate = http_request_get_client_certificate (request)

	return certificate.contents.fingerprint.decode ("ascii") if (certificate) else None

def fingerprint_scope (http_receive, request, key) -> bool:
	fingerprint = fingerprint_get (request)
	if (fingerprint):
		key.add (fingerprint)

	return fingerprint is not None

def answers (name: str):
	"""Returns a handler that says who asked and how many times it ran."""
	@http_json
	def handler (http_receive, request):
		# what empties the cache between two tests
		http_cache_tag (http_receive, name)

		with lock:
			ran[name] = ran.get (name, 0) + 1
			count = ran[name]

		return {"who": fingerprint_get (request), "count": count}

	return handler

@pytest.fixture (scope="module")
def certificates (tmp_path_factory) -> dict:
	"""The files of the certificate of the cerver and of each client, and the ones that the cerver trusts."""
	folder = tmp_path_factory.mktemp ("certificates")
	files = {}

	for name in ("cerver", *CLIENTS):
		(folder / name).mkdir ()
		files[name] = certificate_create (folder / name)

	trusted = folder / "trusted.pem"
	trusted.write_text ("".join (files[name][0].read_text () for name in CLIENTS))
	files["trusted"] = trusted

	return files

@pytest.fixture (scope="module")
def client (certificates):
	def create (port: int) -> int:
		service = http_cerver_configuration (CACHE_NAME, port=port, n_threads=4, handler_type=CERVER_HANDLER_TYPE_EVENTS)
		http_cerver = http_cerver_get (service)
		http_cerver_set_http2 (http_cerver, True)

		chain, key = [str (path).encode ("utf-8") for path in certificates["cerver"]]
		settings = tls_settings_create ()
		assert tls_settings_add_certificate (settings, chain, key) == 0
		assert tls_settings_set_alpn (settings, b"h2,http/1.1") == 0
		assert tls_settings_set_ca (settings, str (certificates["trusted"]).encode ("utf-8"), None) == 0
		tls_settings_set_client_verify (settings, TLS_CLIENT_VERIFY_OPTIONAL)
		assert cerver_set_tls (service, settings) == 0

		cache = HttpCache (http_cerver, CACHE_NAME, max_bytes=CACHE_BYTES, header=True)
		create.cache = cache

		api = http_group (http_cerver, "api")
		for name, scope in (*SCOPES.items (), ("fingerprint", fingerprint_scope)):
			api.get (f"/{name}", cache=cache.route (seconds=CACHE_SECONDS, scope=scope)) (answers (name))

		return service

	with HttpTestClient (create) as test_client:
		test_client.cache = create.cache
		yield test_client

@pytest.fixture (autouse=True)
def records (request):
	ran.clear ()
	if ("client" in request.fixturenames):
		for name in (*SCOPES, "fingerprint"):
			request.getfixturevalue ("client").cache.invalidate (name)

@pytest.fixture
def ask (client, certificates):
	"""Opens a connection of a client, and returns the answers of its requests: who, how many times the handler ran, and
	where it came from. With a session it is resumed; the one of the connection is in `ask.session`. With kept, the
	answers have to be kept, and each request comes after the one before it was."""
	contexts = {}

	def context (who: str | None, protocol: str) -> ssl.SSLContext:
		if ((who, protocol) not in contexts):
			result = ssl.create_default_context (cafile=str (certificates["cerver"][0]))
			result.set_alpn_protocols ([protocol])
			if (who is not None):
				result.load_cert_chain (*[str (path) for path in certificates[who]])

			contexts[(who, protocol)] = result

		return contexts[(who, protocol)]

	def asks (who: str | None, name: str, requests: int = 1, protocol: str = HTTP1, session=None, kept: bool = False) -> list:
		plain = socket.create_connection ((SERVER_ADDRESS, client.port), timeout=REQUEST_SECONDS)
		with context (who, protocol).wrap_socket (plain, server_hostname="localhost", session=session) as connection:
			assert connection.selected_alpn_protocol () == protocol
			assert connection.session_reused == (session is not None)

			result = []
			before = kept_count (client.cerver, CACHE_NAME)
			for answer in CONNECTIONS[protocol] (connection, f"/api/{name}", requests):
				result.append (answer)
				if (kept and (answer[2] == "miss")):
					kept_wait (client.cerver, CACHE_NAME, before)
					before = kept_count (client.cerver, CACHE_NAME)

			asks.session = connection.session

		return result

	return asks

def http1_answers (connection, path: str, requests: int):
	"""Every request comes after the one before it was answered, and after what the caller did with its answer."""
	web = http.client.HTTPConnection ("localhost")
	web.sock = connection

	for _ in range (requests):
		web.request ("GET", path)
		response = web.getresponse ()
		assert response.status == 200

		answer = json.loads (response.read ())
		yield answer["who"], answer["count"], response.headers.get ("X-Cache")

def http2_answers (connection, path: str, requests: int):
	"""Every request is a stream of the same connection, one after the other."""
	web = h2.connection.H2Connection (config=h2.config.H2Configuration (client_side=True, header_encoding="utf-8"))
	web.initiate_connection ()

	for _ in range (requests):
		stream = web.get_next_available_stream_id ()
		web.send_headers (stream, [
			(":method", "GET"), (":scheme", "https"), (":authority", "localhost"), (":path", path)
		], end_stream=True)

		headers, body, ended = {}, b"", False
		while (not ended):
			connection.sendall (web.data_to_send ())
			data = connection.recv (RESPONSE_SIZE)
			assert data, "the cerver closed the connection"

			for event in web.receive_data (data):
				if (isinstance (event, h2.events.ResponseReceived)):
					headers = dict (event.headers)

				elif (isinstance (event, h2.events.DataReceived)):
					body += event.data

				elif (isinstance (event, h2.events.StreamEnded)):
					ended = True

		assert headers[":status"] == "200"
		answer = json.loads (body)
		yield answer["who"], answer["count"], headers.get ("x-cache")

CONNECTIONS = {HTTP1: http1_answers, HTTP2: http2_answers}

@pytest.fixture
def who (certificates) -> dict:
	"""The fingerprint of each client, the SHA-256 of its DER."""
	result = {NOBODY: None}
	for name in CLIENTS:
		der = ssl.PEM_cert_to_DER_cert (certificates[name][0].read_text ())
		result[name] = hashlib.sha256 (der).hexdigest ()

	return result

@pytest.mark.parametrize ("protocol", PROTOCOLS)
class TestScopesOfCerver:

	@pytest.mark.parametrize ("name", SCOPES)
	def test_nothing_is_kept_for_who_presents_a_certificate (self, ask, who, name, protocol):
		for client_name in CLIENTS:
			first = ran.get (name, 0)
			seen = ask (client_name, name, 3, protocol)

			assert [answer[:2] for answer in seen] == [(who[client_name], first + index) for index in (1, 2, 3)]
			assert "hit" not in [answer[2] for answer in seen]

	@pytest.mark.parametrize ("name", SCOPES)
	@pytest.mark.parametrize ("first, second", (("tacos", NOBODY), (NOBODY, "tacos"), ("tacos", "coffee")), ids=str)
	def test_nobody_gets_the_answer_of_another_one (self, ask, who, name, first, second, protocol):
		assert {answer[0] for answer in ask (first, name, 2, protocol)} == {who[first]}
		assert {answer[0] for answer in ask (second, name, 2, protocol)} == {who[second]}

	@pytest.mark.parametrize ("name", SCOPES)
	def test_who_presents_none_gets_a_kept_answer (self, ask, name, protocol):
		"""Without it the tests above would pass with a cache that never keeps anything."""
		assert ask (NOBODY, name, 2, protocol, kept=True) == [(None, 1, "miss"), (None, 1, "hit")]

	@pytest.mark.parametrize ("name", SCOPES)
	def test_a_resumed_session_still_has_its_certificate (self, ask, who, name, protocol):
		assert ask ("tacos", name, 1, protocol)[0][0] == who["tacos"]
		seen = ask ("tacos", name, 2, protocol, session=ask.session)

		assert [answer[:2] for answer in seen] == [(who["tacos"], 2), (who["tacos"], 3)]

		# and it left nothing for the others
		assert ask (NOBODY, name, 1, protocol)[0] == (None, 4, "miss")

@pytest.mark.parametrize ("protocol", PROTOCOLS)
class TestScopeOfTheFingerprint:

	def test_each_client_gets_its_own_kept_answer (self, ask, who, protocol):
		assert ask ("tacos", "fingerprint", 2, protocol, kept=True) == [(who["tacos"], 1, "miss"), (who["tacos"], 1, "hit")]
		assert ask ("coffee", "fingerprint", 2, protocol, kept=True) == [(who["coffee"], 2, "miss"), (who["coffee"], 2, "hit")]
		assert [answer[:2] for answer in ask (NOBODY, "fingerprint", 2, protocol)] == [(None, 3), (None, 4)]

	def test_a_resumed_session_gets_the_one_of_its_client (self, ask, who, protocol):
		ask ("tacos", "fingerprint", 1, protocol, kept=True)
		session = ask.session
		ask ("coffee", "fingerprint", 1, protocol)

		assert ask ("tacos", "fingerprint", 1, protocol, session=session) == [(who["tacos"], 1, "hit")]

class TestAtTheSameTime:

	@pytest.mark.parametrize ("name", (*SCOPES, "fingerprint"))
	def test_the_answers_are_never_mixed (self, client, ask, who, name):
		wrong, failed = [], []

		def asks (client_name: str | None, protocol: str) -> None:
			try:
				for index in range (ROUNDS):
					seen = ask (client_name, f"{name}?page={index % 4}", 2, protocol)
					wrong.extend (answer for answer in seen if (answer[0] != who[client_name]))

					if ((index % 8) == 0):
						client.cache.invalidate (name)

			except Exception as error:
				failed.append (repr (error))

		threads = [
			threading.Thread (target=asks, args=(client_name, protocol))
			for client_name in (*CLIENTS, NOBODY) for protocol in PROTOCOLS
		]
		for thread in threads:
			thread.start ()

		for thread in threads:
			thread.join ()

		assert (wrong, failed) == ([], [])

class TestNotTrustedAnymore:
	"""A certificate that stops being valid with its answers already kept."""

	@pytest.fixture
	def blocked (self) -> set:
		"""The fingerprints that the application does not accept."""
		return set ()

	@pytest.fixture
	def trusted (self, certificates, tmp_path):
		"""The authorities of the cerver of the test, that changes them."""
		result = tmp_path / "trusted.pem"
		result.write_text (certificates["trusted"].read_text ())

		return result

	@pytest.fixture
	def service (self, certificates, blocked, trusted):
		def checks (http_receive, request, key) -> bool:
			return (fingerprint_get (request) not in blocked) and fingerprint_scope (http_receive, request, key)

		@http_json
		def handler (http_receive, request):
			fingerprint = fingerprint_get (request)

			return {"who": fingerprint, "allowed": fingerprint not in blocked}

		def create (port: int) -> int:
			service = http_cerver_configuration (CACHE_NAME, port=port, n_threads=4, handler_type=CERVER_HANDLER_TYPE_EVENTS)
			http_cerver = http_cerver_get (service)

			settings = tls_settings_create ()
			assert tls_settings_add_certificate (settings, *[str (path).encode ("utf-8") for path in certificates["cerver"]]) == 0
			assert tls_settings_set_ca (settings, str (trusted).encode ("utf-8"), None) == 0
			tls_settings_set_client_verify (settings, TLS_CLIENT_VERIFY_OPTIONAL)
			assert cerver_set_tls (service, settings) == 0

			cache = HttpCache (http_cerver, CACHE_NAME, max_bytes=CACHE_BYTES, header=True)

			api = http_group (http_cerver, "api")
			api.get ("/direct") (handler)
			api.get ("/kept", cache=cache.route (seconds=CACHE_SECONDS, scope=fingerprint_scope)) (handler)
			api.get ("/checked", cache=cache.route (seconds=CACHE_SECONDS, scope=checks)) (handler)

			return service

		with HttpTestClient (create) as test_client:
			yield test_client

	@pytest.fixture
	def connect (self, service, certificates):
		context = ssl.create_default_context (cafile=str (certificates["cerver"][0]))
		context.load_cert_chain (*[str (path) for path in certificates["tacos"]])

		# the errors of the certificate of a client come in the handshake
		context.maximum_version = ssl.TLSVersion.TLSv1_2

		def connects (session=None):
			plain = socket.create_connection ((SERVER_ADDRESS, service.port), timeout=REQUEST_SECONDS)

			return context.wrap_socket (plain, server_hostname="localhost", session=session)

		return connects

	def get (self, connection, name: str) -> tuple:
		web = http.client.HTTPConnection ("localhost")
		web.sock = connection
		web.request ("GET", f"/api/{name}")
		response = web.getresponse ()
		assert response.status == 200

		answer = json.loads (response.read ())

		return answer["who"], answer["allowed"], response.headers.get ("X-Cache")

	def test_an_authority_that_is_removed (self, service, connect, certificates, trusted, who):
		with connect () as connection:
			assert self.get (connection, "kept") == (who["tacos"], True, "miss")

			trusted.write_text (certificates["coffee"][0].read_text ())
			assert cerver_tls_reload (service.cerver) == 0

			# an open connection keeps its certificate, with the cache and without it
			assert self.get (connection, "direct")[0] == who["tacos"]
			assert self.get (connection, "kept") == (who["tacos"], True, "hit")

			for session in (None, connection.session):
				with pytest.raises (ssl.SSLError):
					connect (session)

	def test_a_check_of_the_handler_does_not_run_with_a_kept_answer (self, connect, blocked, who):
		with connect () as connection:
			for name in ("kept", "checked"):
				assert self.get (connection, name) == (who["tacos"], True, "miss")

			blocked.add (who["tacos"])

			assert self.get (connection, "direct")[1] is False
			assert self.get (connection, "kept") == (who["tacos"], True, "hit")

			# the scope runs in every request
			who_asked, allowed, source = self.get (connection, "checked")
			assert (who_asked, allowed) == (who["tacos"], False)
			assert source != "hit"

class TestDeclaration:

	@pytest.mark.parametrize ("name", SCOPES)
	def test_a_route_that_asks_for_a_certificate_does_not_start (self, name):
		errors = []

		def create (port: int) -> int:
			service = http_cerver_configuration (CACHE_NAME, port=port, handler_type=CERVER_HANDLER_TYPE_EVENTS)
			http_cerver = http_cerver_get (service)
			cache = HttpCache (http_cerver, CACHE_NAME, max_bytes=CACHE_BYTES)

			group = http_cerver_group_create (http_cerver, b"api")
			endpoint = http_group_get (group, b"/boards", http_handler (answers ("declared")))
			http_endpoint_set_client_certificate (endpoint, HTTP_CLIENT_CERTIFICATE_REQUIRED)
			errors.append (http_endpoint_set_cache (endpoint, cache.cache, CACHE_SECONDS, SCOPES[name]))

			return service

		with pytest.raises (RuntimeError):
			with HttpTestClient (create):
				pass

		assert errors == [0]
