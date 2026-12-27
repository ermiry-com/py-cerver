"""A complete service: users, organizations with roles and their notes in MongoDB, with its
checked settings, its errors, the schemas and the handler of its routes, its controllers and a
periodic job, run until SIGINT or SIGTERM (the signal of docker stop).

	pip install -r examples/service/requirements.txt
	mkdir -p keys && (umask 077 && head -c 64 /dev/urandom | base64 | tr -d '\n' > keys/notes.key)
	JWT_KEY_FILE=keys/notes.key python3 examples/service/main.py

	curl -X POST http://localhost:8080/api/users -d '{"email": "ana@example.com", "name": "Ana", "password": "a long password"}'
	TOKEN=$(curl -s -X POST http://localhost:8080/api/login -d '{"email": "ana@example.com", "password": "a long password"}' | jq -r .token)
	ORGANIZATION=$(curl -s -X POST http://localhost:8080/api/organizations -H "Authorization: $TOKEN" -d '{"name": "Team"}' | jq -r .id)
	curl -X POST http://localhost:8080/api/organizations/$ORGANIZATION/notes -H "Authorization: $TOKEN" -d '{"title": "first", "tags": ["a"]}'
	curl "http://localhost:8080/api/organizations/$ORGANIZATION/notes?tag=a" -H "Authorization: $TOKEN"
	curl -i http://localhost:8080/api/organizations        # 401, there is no token
"""

import hmac
import sys

from cerver import cerver_init, cerver_end, cerver_run, cerver_create_web
from cerver import cerver_set_alias, cerver_set_receive_buffer_size, cerver_set_thpool_n_threads
from cerver import cerver_set_handler_type, cerver_set_reusable_address_flags
from cerver import cerver_update_interval_configure
from cerver import CERVER_HANDLER_TYPE_THREADS
from cerver import cerver_version_print_full, pycerver_version_print_full
from cerver.callbacks import callback_wrap
from cerver.http import HTTP_ROUTE_AUTH_TYPE_CUSTOM, HTTP_TRUSTED_PROXIES_LIST, JWT_ALG_HS256
from cerver.http import HttpAuthenticationHandler
from cerver.http import http_cerver_enable_admin_routes, http_cerver_enable_admin_routes_authentication
from cerver.http import http_cerver_admin_routes_set_authentication_handler
from cerver.http import http_request_get_custom_header_string
from cerver.http import http_cerver_get, http_cerver_set_request_id, http_cerver_set_trace_context
from cerver.http import http_cerver_set_trusted_proxies, http_cerver_add_trusted_proxy
from cerver.http import http_cerver_auth_configuration, http_cerver_auth_set_jwt_require_expiration
from cerver.http import http_cerver_auth_set_jwt_issuer, http_cerver_auth_set_jwt_audience
from cerver.http import http_cerver_set_max_body_size, http_cerver_set_health_listener
from cerver.http import http_cerver_limiter_create, http_limiter_set_rate
from cerver.utils import LOG_FORMAT_JSON, cerver_log_debug, cerver_log_error, cerver_log_set_format

from config import config
from controllers import notes
from db import db_init, db_end
from routes import routes_register

# the time of the rate of the accounts
ACCOUNTS_MILLISECONDS = 1000

# the header with the key of who operates the service
METRICS_KEY_HEADER = "X-Metrics-Key"

# the results of an authentication handler
AUTHENTICATED = 0
REJECTED = 1

def metrics_authenticate (http_receive, request) -> int:
	"""Authenticates a request to the admin routes, with the key of the settings."""
	key = http_request_get_custom_header_string (request, METRICS_KEY_HEADER)

	# a request without the header never matches, whatever the key is
	matches = bool (key) and hmac.compare_digest (key.encode ("utf-8"), config.METRICS_KEY.reveal ().encode ("utf-8"))

	return AUTHENTICATED if (matches) else REJECTED

# kept by the module: cerver calls it while the service runs
metrics_authentication = callback_wrap (metrics_authenticate, HttpAuthenticationHandler)

def cleanup (cerver, args) -> None:
	"""Runs every CLEANUP_INTERVAL seconds in a thread of the cerver."""
	try:
		removed = notes.notes_cleanup ()
		if (removed):
			cerver_log_debug (f"Removed {removed} expired notes")

	except Exception as error:
		cerver_log_error (f"The cleanup of the notes failed: {type (error).__name__}")

def service_create (port: int = config.PORT) -> int:
	"""Creates and configures the cerver of the service, without starting it."""
	service = cerver_create_web (f"{config.SERVICE_NAME}-service".encode ("utf-8"), port, config.CONNECTION_QUEUE)

	cerver_set_alias (service, config.SERVICE_NAME.encode ("utf-8"))
	cerver_set_receive_buffer_size (service, config.RECEIVE_BUFFER_SIZE)
	cerver_set_thpool_n_threads (service, config.THREADS)
	cerver_set_handler_type (service, CERVER_HANDLER_TYPE_THREADS)
	cerver_set_reusable_address_flags (service, True)

	cerver_update_interval_configure (service, cleanup, config.CLEANUP_INTERVAL)

	http_cerver = http_cerver_get (service)
	# with both, each message of the log in JSON says the request that wrote it, and the trace that a proxy started
	http_cerver_set_request_id (http_cerver, True)
	http_cerver_set_trace_context (http_cerver, True)
	http_cerver_set_trusted_proxies (http_cerver, HTTP_TRUSTED_PROXIES_LIST)
	http_cerver_add_trusted_proxy (http_cerver, config.TRUSTED_PROXY.encode ("utf-8"))

	# with HS256 the same secret signs and validates, and a token without its expiration is rejected
	http_cerver_auth_configuration (http_cerver, JWT_ALG_HS256, config.JWT_KEY_FILE, config.JWT_KEY_FILE)
	http_cerver_auth_set_jwt_require_expiration (http_cerver, True)
	http_cerver_auth_set_jwt_issuer (http_cerver, config.TOKEN_ISSUER.encode ("utf-8"))
	http_cerver_auth_set_jwt_audience (http_cerver, config.TOKEN_AUDIENCE.encode ("utf-8"))

	# for the routes without their own limit, also the ones that do not expect a body
	http_cerver_set_max_body_size (http_cerver, config.MAX_BODY_SIZE)

	# answered by its own thread, also when every handler is busy: what the check of the container asks
	if ((config.HEALTH_PORT is not None) and http_cerver_set_health_listener (http_cerver, None, config.HEALTH_PORT)):
		raise RuntimeError ("The health listener could not be set")

	# a login costs a slow hash on purpose and an account is a document: each client gets a few of them.
	# Every copy of the service counts its own
	accounts = http_cerver_limiter_create (http_cerver, b"accounts")
	if (not accounts):
		raise RuntimeError ("The limiter of the accounts could not be created: its routes would have no limit")

	http_limiter_set_rate (accounts, config.ACCOUNTS_RATE, ACCOUNTS_MILLISECONDS, config.ACCOUNTS_BURST)

	# the admin routes of cerver (its metrics, its stats and its versions), for who operates the service. The second
	# and the third line are not optional: without them, the first one alone gives all of it to anyone
	if (config.METRICS_KEY is not None):
		http_cerver_enable_admin_routes (http_cerver, True)
		http_cerver_enable_admin_routes_authentication (http_cerver, HTTP_ROUTE_AUTH_TYPE_CUSTOM)
		http_cerver_admin_routes_set_authentication_handler (http_cerver, metrics_authentication)

	routes_register (http_cerver, config.MAX_BODY_SIZE, accounts, config.OPENAPI)

	return service

def main () -> int:
	if (config.LOG_JSON):
		cerver_log_set_format (LOG_FORMAT_JSON)

	cerver_init ()

	cerver_version_print_full ()
	pycerver_version_print_full ()

	db_init ()

	service = service_create ()

	# cerver_run () returns after the signal, the drain of the requests and the teardown
	result = cerver_run (service)

	db_end ()
	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
