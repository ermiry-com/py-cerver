"""A body that is read by pieces while it arrives: a large file is never whole in memory, and its limit is the one of
its endpoint. In HTTP/1.1 it needs the threads of CERVER_HANDLER_TYPE_THREADS: an event loop gives the body whole, as
one piece.

	python3 examples/requests/streaming.py
	curl http://localhost:8080/api/digests -X POST -T large.iso
	MAX_BODY_SIZE=16 python3 examples/requests/streaming.py     # 413 for a larger body
"""

import hashlib
import os
import sys

from cerver import CERVER_HANDLER_TYPE_THREADS
from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_run
from cerver.http import HTTP_STATUS_OK
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_request_body_stream
from cerver.http import http_response_json_send
from cerver.utils import cerver_log_warning

SERVICE_NAME = "streaming"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

# 8 GB, a body over it is a 413
MAX_BODY_SIZE = int (os.environ.get ("MAX_BODY_SIZE", 1 << 33))

def register (http_cerver: int) -> None:
	digests = http_group (http_cerver, "api/digests")

	@digests.post ("/", body_streaming=True, max_body_size=MAX_BODY_SIZE)
	def digest_create (http_receive, request):
		"""POST /api/digests, the SHA-256 of a body of any size"""
		digest, length = hashlib.sha256 (), 0

		try:
			for piece in http_request_body_stream (request):
				digest.update (piece)
				length += len (piece)

		except OSError as error:
			# without a response of the handler, cerver answers the error of the body: 413, 400 or 408
			cerver_log_warning (f"The body was not read: {error}")
			return

		http_response_json_send (http_receive, HTTP_STATUS_OK, {"sha256": digest.hexdigest (), "length": length})

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (
		SERVICE_NAME, port=SERVICE_PORT, handler_type=CERVER_HANDLER_TYPE_THREADS
	)

	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
