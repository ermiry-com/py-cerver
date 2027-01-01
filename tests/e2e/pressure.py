"""A web server of the e2e tier whose threads can be taken by clients that do not read their responses.

Usage: pressure.py <port> <relief, 1 to turn it on, 0 for the default>
"""

import sys

from cerver import cerver_create_web, cerver_run, cerver_set_handler_type
from cerver import cerver_set_reusable_address_flags, cerver_set_thpool_n_threads
from cerver.http import HTTP_CONTENT_TYPE_TXT, HTTP_STATUS_OK
from cerver.http import http_cerver_get, http_cerver_get_send_pressure_cuts
from cerver.http import http_cerver_set_send_pressure_relief, http_cerver_set_send_timeout_milliseconds
from cerver.http import http_send_response
from cerver.http.decorators import HttpGroup

from handler import handler_type
from handler import keep_alive_configure

PRESSURE_NAME = b"pycerver-pressure"
PRESSURE_THREADS = 2
PRESSURE_CONNECTION_QUEUE = 16

# without the relief, a client that does not read keeps its thread for all this time
SEND_TIMEOUT_MILLISECONDS = 12000

# far bigger than the socket buffers of the loopback
BIG_BODY_SIZE = 1 << 26

def main (port: int, relief: bool) -> int:
	cerver = cerver_create_web (PRESSURE_NAME, port, PRESSURE_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, handler_type ())
	cerver_set_thpool_n_threads (cerver, PRESSURE_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	http_cerver = http_cerver_get (cerver)
	keep_alive_configure (http_cerver)
	http_cerver_set_send_timeout_milliseconds (http_cerver, SEND_TIMEOUT_MILLISECONDS)

	# it is off by default
	if (relief):
		http_cerver_set_send_pressure_relief (http_cerver, True)

	api = HttpGroup.create (http_cerver, "api/pressure")

	@api.get ("big")
	def big_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, bytes (BIG_BODY_SIZE), content_type=HTTP_CONTENT_TYPE_TXT)

	@api.get ("cuts")
	def cuts_handler (http_receive, request):
		cuts = http_cerver_get_send_pressure_cuts (http_cerver)
		http_send_response (http_receive, HTTP_STATUS_OK, str (cuts), content_type=HTTP_CONTENT_TYPE_TXT)

	return cerver_run (cerver)

if __name__ == "__main__":
	sys.exit (main (int (sys.argv[1]), sys.argv[2] == "1"))
