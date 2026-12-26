"""Signed links and signed requests: a link of a download that ends by itself, and a request that proves who sent it.

	python3 examples/auth/signatures.py
	curl -s http://localhost:8080/api/reports/42/link               # the link, it lives 60 seconds
	curl -i "http://localhost:8080<the link>"                       # the report
	curl -i http://localhost:8080/api/reports/42/file               # 403, like an expired link

A signed link is a key: who has it, gets in. With nginx in front, log "$uri" instead of "$request" in its location, so
the query with the signature is not kept:

	log_format signed '$remote_addr [$time_local] "$request_method $uri" $status $body_bytes_sent';

The secrets come from the environment in a real service, never from the code.
"""

import os
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_CONTENT_TYPE_TXT, HTTP_SIGNED_URL_HEADERS
from cerver.http import SignatureKeys
from cerver.http import http_cerver_configuration, http_cerver_get, http_group
from cerver.http import http_json, http_request_get_body_string, http_request_get_named_param_string
from cerver.http import http_response_stream_send
from cerver.http import http_signed_request, http_signed_url, signed_url

SERVICE_NAME = "signatures"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

LINK_SECONDS = 60

# the first one signs and both verify: the links of the old one work until they end
keys = SignatureKeys ({
	"2026-12": os.environ.get ("SIGNATURE_SECRET", "an example secret of 32 bytes!!!"),
	"2026-11": os.environ.get ("SIGNATURE_OLD_SECRET", "the secret of the month before!!")
})

def register (http_cerver: int) -> None:
	api = http_group (http_cerver, "api")

	@api.get ("/reports/:id/link")
	@http_json
	def report_link (http_receive, request):
		report = http_request_get_named_param_string (request, "id")

		return {"link": signed_url (keys, f"/api/reports/{report}/file", expires=LINK_SECONDS)}

	@api.get ("/reports/:id/file")
	@http_signed_url (keys)
	def report_file (http_receive, request):
		report = http_request_get_named_param_string (request, "id")

		# a handler that sends its own response gives it the headers of a signed link
		http_response_stream_send (
			http_receive, iter ([f"The report {report}\n".encode ("utf-8")]),
			content_type=HTTP_CONTENT_TYPE_TXT, headers=HTTP_SIGNED_URL_HEADERS
		)

	# who calls sends the headers of signed_request_headers (keys, "POST", "/api/events", body=body)
	@api.post ("/events")
	@http_json
	@http_signed_request (keys)
	def event_create (http_receive, request):
		return {"received": len (http_request_get_body_string (request) or "")}

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
