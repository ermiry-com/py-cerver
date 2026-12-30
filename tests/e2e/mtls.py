"""A web server of the e2e tier with routes that ask for the certificate of the client, started by the tests as a
subprocess.

Its TLS asks for a certificate and takes a client without one (TLS_CLIENT_VERIFY_OPTIONAL), and it serves HTTP/1.1 and
HTTP/2. The routes of a client with a certificate count each run of their handler:

- GET and POST /api/route ask for it in the endpoint, POST /api/route/stream also reads its body by pieces
- GET and POST /api/group/item get it from their group, and /api/group/below/item from the group of its group
- GET /api/open asks for nothing
- GET /api/runs answers how many times each handler ran, without a certificate

Usage: mtls.py <port> <chain> <key> <authority>, the authority is the one of the certificates of the clients
"""

import sys
from ctypes import c_void_p
from threading import Lock

from cerver import cerver_create_web, cerver_run, cerver_set_handler_type
from cerver import cerver_set_reusable_address_flags, cerver_set_thpool_n_threads
from cerver.http import HTTP_CLIENT_CERTIFICATE_REQUIRED, HTTP_STATUS_OK
from cerver.http import http_cerver_get, http_cerver_group_create, http_cerver_set_http2
from cerver.http import http_endpoint_set_body_streaming, http_endpoint_set_client_certificate
from cerver.http import http_group_create, http_group_get, http_group_post, http_group_set_client_certificate
from cerver.http import http_request_body_stream
from cerver.http import http_request_get_client_certificate
from cerver.http import http_send_response
from cerver.http.decorators import http_handler
from cerver.tls import TLS_CLIENT_VERIFY_OPTIONAL
from cerver.tls import cerver_set_tls
from cerver.tls import tls_settings_add_certificate
from cerver.tls import tls_settings_create
from cerver.tls import tls_settings_set_alpn
from cerver.tls import tls_settings_set_ca
from cerver.tls import tls_settings_set_client_verify

from handler import handler_type
from handler import keep_alive_configure

MTLS_NAME = b"pycerver-mtls"
MTLS_THREADS = 8
MTLS_CONNECTION_QUEUE = 16
MTLS_ALPN = b"h2,http/1.1"

runs = {}
runs_lock = Lock ()

# what cerver calls is kept while it runs
handlers = []

def _counted (name: str, streaming: bool = False):
	"""Returns a handler that counts its runs and answers whether its client has a certificate."""
	def counted_handler (http_receive, request):
		with runs_lock:
			runs[name] = runs.get (name, 0) + 1

		length = sum (len (piece) for piece in http_request_body_stream (request)) if (streaming) else 0
		certificate = bool (http_request_get_client_certificate (request))

		http_send_response (http_receive, HTTP_STATUS_OK, {"name": name, "certificate": certificate, "length": length})

	handlers.append (http_handler (counted_handler))

	return handlers[-1]

def _runs_handler (http_receive, request):
	with runs_lock:
		result = dict (runs)

	http_send_response (http_receive, HTTP_STATUS_OK, result)

def _routes (http_cerver: c_void_p) -> None:
	api = http_cerver_group_create (http_cerver, b"api")

	handlers.append (http_handler (_runs_handler))
	http_group_get (api, b"runs", handlers[-1])
	http_group_get (api, b"open", _counted ("open"))

	stream = http_group_post (api, b"route/stream", _counted ("route stream", True))
	http_endpoint_set_body_streaming (stream, True)

	for endpoint in (
		http_group_get (api, b"route", _counted ("route get")), http_group_post (api, b"route", _counted ("route post")),
		stream
	):
		http_endpoint_set_client_certificate (endpoint, HTTP_CLIENT_CERTIFICATE_REQUIRED)

	group = http_group_create (api, b"group")
	http_group_set_client_certificate (group, HTTP_CLIENT_CERTIFICATE_REQUIRED)
	http_group_get (group, b"item", _counted ("group get"))
	http_group_post (group, b"item", _counted ("group post"))
	http_group_post (http_group_create (group, b"below"), b"item", _counted ("below post"))

def _tls (cerver: c_void_p, chain: bytes, key: bytes, authority: bytes) -> int:
	settings = tls_settings_create ()
	failed = tls_settings_add_certificate (settings, chain, key)
	failed |= tls_settings_set_ca (settings, authority, None)
	failed |= tls_settings_set_alpn (settings, MTLS_ALPN)
	tls_settings_set_client_verify (settings, TLS_CLIENT_VERIFY_OPTIONAL)

	return failed | cerver_set_tls (cerver, settings)

def main (port: int, certificate: list) -> int:
	cerver = cerver_create_web (MTLS_NAME, port, MTLS_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, handler_type ())
	cerver_set_thpool_n_threads (cerver, MTLS_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	http_cerver = http_cerver_get (cerver)
	keep_alive_configure (http_cerver)
	_routes (http_cerver)

	failed = http_cerver_set_http2 (http_cerver, True) | _tls (cerver, *certificate)

	return failed or cerver_run (cerver)

if __name__ == "__main__":
	sys.exit (main (int (sys.argv[1]), [path.encode ("utf-8") for path in sys.argv[2:]]))
