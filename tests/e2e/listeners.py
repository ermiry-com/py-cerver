"""A web server of the e2e tier with several listeners (cerver 2.1b-30), started by the tests as a subprocess.

- the main port, without TLS, serves the routes of every listener
- the admin port also serves /api/admin, that reloads the certificates, and its subgroup, that do not exist in the other ones
- the secure port has its own TLS, whose responses have HSTS
- the redirect port answers every request with a 308 to the secure one

Usage: listeners.py <port> <admin port> <secure port> <redirect port> <chain> <key>
"""

import os
import socket
import sys

from cerver import cerver_create_web
from cerver import cerver_get_n_listeners
from cerver import cerver_listener_get_accepted
from cerver import cerver_listener_get_port
from cerver import cerver_run
from cerver import cerver_set_handler_type
from cerver import cerver_set_reusable_address_flags
from cerver import cerver_set_thpool_n_threads
from cerver import listener_add
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_hsts
from cerver.http import http_cerver_set_https_redirect
from cerver.http import http_cerver_set_not_found_handler
from cerver.http import http_group
from cerver.http import http_receive_get_sock_fd
from cerver.http import http_send_response
from cerver.tls import cerver_listener_set_tls
from cerver.tls import cerver_tls_reload
from cerver.tls import tls_settings_add_certificate
from cerver.tls import tls_settings_create

from handler import handler_type
from handler import keep_alive_configure

LISTENERS_NAME = b"pycerver-listeners"
LISTENERS_THREADS = 4
LISTENERS_CONNECTION_QUEUE = 16

REDIRECT_HOST = b"localhost"
HSTS_MAX_AGE = 300

def _port (http_receive) -> int:
	"""The port that the connection of a request came to."""
	with socket.socket (fileno=os.dup (http_receive_get_sock_fd (http_receive))) as connection:
		return connection.getsockname ()[1]

def _routes (cerver, http_cerver, admin: int) -> None:
	public = http_group (http_cerver, "api/public")

	@public.get ("port")
	def port_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"port": _port (http_receive)})

	group = http_group (http_cerver, "api/admin", listener=admin)

	@group.get ("listeners")
	def listeners_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"listeners": [
			{"port": cerver_listener_get_port (cerver, listener), "accepted": cerver_listener_get_accepted (cerver, listener)}
			for listener in range (cerver_get_n_listeners (cerver))
		]})

	@group.post ("reload")
	def reload_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"failed": cerver_tls_reload (cerver)})

	inherited = group.subgroup ("inherited")

	@inherited.get ("hello")
	def hello_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"msg": "Hello from the admin port!"})

def main (port: int, admin_port: int, secure_port: int, redirect_port: int, chain: bytes, key: bytes) -> int:
	cerver = cerver_create_web (LISTENERS_NAME, port, LISTENERS_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, handler_type ())
	cerver_set_thpool_n_threads (cerver, LISTENERS_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	admin = listener_add (cerver, admin_port)
	secure = listener_add (cerver, secure_port)
	redirect = listener_add (cerver, redirect_port)

	settings = tls_settings_create ()
	failed = tls_settings_add_certificate (settings, chain, key)
	failed |= cerver_listener_set_tls (cerver, secure, settings)

	http_cerver = http_cerver_get (cerver)
	keep_alive_configure (http_cerver)
	http_cerver_set_not_found_handler (http_cerver)
	failed |= http_cerver_set_https_redirect (http_cerver, redirect, REDIRECT_HOST, secure_port)
	failed |= http_cerver_set_hsts (http_cerver, HSTS_MAX_AGE, False, False)

	_routes (cerver, http_cerver, admin)

	return failed or cerver_run (cerver)

if __name__ == "__main__":
	sys.exit (main (*(int (port) for port in sys.argv[1:5]), *(path.encode ("utf-8") for path in sys.argv[5:7])))
