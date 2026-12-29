"""A web server whose responses are created and released by many threads at once, started by test_gil.py as a subprocess.

gil.py <port>: cerver_run () until a signal. Next to the requests, that create and release their responses, there are
threads of Python that release more of them than what a thread keeps, so all of them go through the list of cerver and its
mutex, others that call cerver without the GIL, and responses that only the collector of Python releases.
"""

import gc
import sys
import threading

from cerver import cerver_create_web
from cerver import cerver_run
from cerver import cerver_set_handler_type
from cerver import cerver_set_reusable_address_flags
from cerver import cerver_set_thpool_n_threads
from cerver.http import HTTP_CONTENT_TYPE_JSON
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_keep_alive
from cerver.http import http_group
from cerver.http import http_json
from cerver.http import http_response_add_content_length_header
from cerver.http import http_response_add_content_type_header
from cerver.http import http_response_compile
from cerver.http import http_response_create
from cerver.http import http_response_delete

from handler import handler_type

SERVER_NAME = b"pycerver-gil"
SERVER_THREADS = 4
SERVER_CONNECTION_QUEUE = 32

BODY = b'{"status": "ok"}'

# more than the 16 responses that a thread of cerver keeps for itself
RESPONSES = 64

RELEASERS = 3

ended = threading.Event ()

class Garbage:
	"""A response in a cycle: the collector releases it, in the thread that it runs in and at any line of it."""

	def __init__ (self):
		self.response = http_response_create (HTTP_STATUS_OK, BODY, len (BODY))
		self.cycle = self

	def __del__ (self):
		http_response_delete (self.response)

def create () -> int:
	response = http_response_create (HTTP_STATUS_OK, BODY, len (BODY))
	http_response_add_content_type_header (response, HTTP_CONTENT_TYPE_JSON)
	http_response_add_content_length_header (response, len (BODY))
	return response

def release () -> None:
	while (not ended.is_set ()):
		for response in [create () for _ in range (RESPONSES)]:
			# this one releases the GIL
			http_response_compile (response)
			http_response_delete (response)

def collect () -> None:
	while (not ended.is_set ()):
		for _ in range (RESPONSES):
			Garbage ()

		gc.collect ()

def main (port: int) -> int:
	cerver = cerver_create_web (SERVER_NAME, port, SERVER_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, handler_type ())
	cerver_set_thpool_n_threads (cerver, SERVER_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	http_cerver = http_cerver_get (cerver)
	http_cerver_set_keep_alive (http_cerver, True)

	group = http_group (http_cerver, "api")

	@group.get ("data")
	@http_json
	def data (http_receive, request):
		Garbage ()
		return {"status": "ok"}

	threads = [threading.Thread (target=release) for _ in range (RELEASERS)] + [threading.Thread (target=collect)]
	for thread in threads:
		thread.start ()

	# the threads go on during the whole stop
	result = cerver_run (cerver)

	ended.set ()
	for thread in threads:
		thread.join ()

	return result

if __name__ == "__main__":
	sys.exit (main (int (sys.argv[1])))
