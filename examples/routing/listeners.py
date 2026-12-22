"""Two ports of the same cerver: the routes of the administration are only in the second one, that can listen in
another address, and they are a 404 in the public one.

	python3 examples/routing/listeners.py
	curl http://localhost:8080/api/items
	curl http://localhost:8080/api/admin/status     # 404, the group is only in the admin port
	curl http://localhost:8081/api/admin/status
"""

import os
import sys

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import cerver_end
from cerver import cerver_get_n_listeners
from cerver import cerver_init
from cerver import cerver_run
from cerver import listener_add
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_response_json_send

SERVICE_NAME = "listeners"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

# only this machine reaches the admin port
ADMIN_ADDRESS = "127.0.0.1"
ADMIN_PORT = int (os.environ.get ("ADMIN_PORT", SERVICE_PORT + 1))

def register (service: int, http_cerver: int, admin_listener: int) -> None:
	"""Registers a group for every port and the one of the administration."""
	items = http_group (http_cerver, "api/items")

	@items.get ("/")
	def items_get (http_receive, request):
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"items": ["first item"]})

	admin = http_group (http_cerver, "api/admin", listener=admin_listener)

	@admin.get ("status")
	def status_get (http_receive, request):
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"listeners": cerver_get_n_listeners (service)})

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (
		SERVICE_NAME, port=SERVICE_PORT, handler_type=CERVER_HANDLER_TYPE_EVENTS
	)

	register (service, http_cerver_get (service), listener_add (service, ADMIN_PORT, ADMIN_ADDRESS))

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
