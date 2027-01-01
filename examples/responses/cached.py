"""Responses that are kept: the first request of an organization computes its board, and the next ones get that answer.

A kept answer does not run its handler nor what it checks. The scope says for whom an answer is: here the organization
of the token. There is no way to keep a route without a scope.

	python3 examples/responses/cached.py
	TACOS=$(curl -s -X POST http://localhost:8080/api/login -d '{"organization": "tacos"}' | jq -r .token)
	COFFEE=$(curl -s -X POST http://localhost:8080/api/login -d '{"organization": "coffee"}' | jq -r .token)
	curl -i http://localhost:8080/api/boards -H "Authorization: $TACOS"             # X-Cache: miss, it takes a second
	curl -i http://localhost:8080/api/boards -H "Authorization: $TACOS"             # X-Cache: hit, at once
	curl -i http://localhost:8080/api/boards -H "Authorization: $COFFEE"            # the one of coffee, a miss
	curl -X POST http://localhost:8080/api/boards -H "Authorization: $TACOS"        # the next one of tacos is a miss
	curl -i http://localhost:8080/api/plans                                         # the same for everyone
"""

import os
import secrets
import sys
import tempfile
import time

from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_run
from cerver.http import HTTP_ROUTE_AUTH_TYPE_BEARER
from cerver.http import HTTP_STATUS_BAD_REQUEST
from cerver.http import HTTP_STATUS_OK
from cerver.http import HttpCache
from cerver.http import JWT_ALG_HS256
from cerver.http import http_cache_tag
from cerver.http import http_cerver_auth_configuration
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_group_set_auth
from cerver.http import http_group_set_decode_data_into_json
from cerver.http import http_json
from cerver.http import http_jwt_create_and_send
from cerver.http import http_request_get_body_json
from cerver.http import http_request_get_decoded_json
from cerver.http import http_response_json_error_send

SERVICE_NAME = "cached"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

KEY_BYTES = 64

CACHE_BYTES = 16 * 1024 * 1024

BOARD_CACHE_SECONDS = 30
PLANS_CACHE_SECONDS = 600

# what a board takes to be computed, in seconds
BOARD_SECONDS = 1

# how many times each organization changed its board
versions = {}

def board_scope (http_receive, request, key) -> bool:
	"""All that the handler looks at besides its url: with a role in its token that changes the board, also the role."""
	user = http_request_get_decoded_json (request)
	if (user is None):
		return False

	key.add (user["organization"])

	return True

def board_tag (organization: str) -> str:
	return f"board:{organization}"

def register (http_cerver: int) -> None:
	cache = HttpCache (http_cerver, "boards", max_bytes=CACHE_BYTES, header=True)

	api = http_group (http_cerver, "api")

	@api.post ("/login")
	def login (http_receive, request):
		body = http_request_get_body_json (request) or {}
		organization = body.get ("organization")
		if (isinstance (organization, str) and organization):
			http_jwt_create_and_send (http_receive, HTTP_STATUS_OK, {"organization": organization, "issued": int (time.time ())})

		else:
			http_response_json_error_send (http_receive, HTTP_STATUS_BAD_REQUEST, b"Missing organization!")

	@api.get ("/plans", cache=cache.route (seconds=PLANS_CACHE_SECONDS, scope=HttpCache.PUBLIC))
	@http_json
	def plans (http_receive, request):
		"""GET /api/plans, a cerver whose public route has an authentication does not start"""
		return {"plans": ["free", "team"]}

	boards = http_group (http_cerver, "api/boards")
	http_group_set_auth (boards.group, HTTP_ROUTE_AUTH_TYPE_BEARER)
	http_group_set_decode_data_into_json (boards.group)

	@boards.get ("/", cache=cache.route (seconds=BOARD_CACHE_SECONDS, scope=board_scope))
	@http_json
	def board (http_receive, request):
		"""GET /api/boards"""
		organization = http_request_get_decoded_json (request)["organization"]
		http_cache_tag (http_receive, board_tag (organization))

		time.sleep (BOARD_SECONDS)

		return {"organization": organization, "version": versions.get (organization, 0)}

	@boards.post ("/")
	@http_json
	def board_update (http_receive, request):
		"""POST /api/boards, the answers are invalidated after the change was written, never before"""
		organization = http_request_get_decoded_json (request)["organization"]

		versions[organization] = versions.get (organization, 0) + 1
		cache.invalidate (board_tag (organization))

		return {"version": versions[organization]}

def main () -> int:
	cerver_init ()

	with tempfile.NamedTemporaryFile ("wb", suffix=".key", delete=False) as key:
		key.write (secrets.token_hex (KEY_BYTES).encode ("utf-8"))

	# the answers are only kept with the event loops, its default
	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)
	http_cerver = http_cerver_get (service)

	http_cerver_auth_configuration (http_cerver, JWT_ALG_HS256, key.name, key.name)

	register (http_cerver)

	result = cerver_run (service)

	os.unlink (key.name)
	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
