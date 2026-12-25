"""Downloads that are sent while they are produced: a CSV from its rows and a ZIP from its files, so the memory of the
service does not grow with them and the client starts to receive before they are complete.

	python3 examples/responses/downloads.py
	curl -OJ http://localhost:8080/api/visits.csv
	curl -OJ http://localhost:8080/api/examples.zip
"""

import os
import sys
from pathlib import Path
from typing import Iterator

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_JSON_RESPONDED
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_json
from cerver.http import http_response_csv_send, http_response_zip_send

SERVICE_NAME = "downloads"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

EXAMPLES = Path (__file__).resolve ().parent.parent

VISITS = 100_000

def visits_rows () -> Iterator [list]:
	"""The rows of a query, usually the ones of a cursor."""
	yield ["visit", "store"]

	for index in range (VISITS):
		yield [index, f"store {index % 100}"]

def register (http_cerver: int) -> None:
	api = http_group (http_cerver, "api")

	# with http_json, an error before the first bytes answers 500 and any other one gets to the log
	@api.get ("/visits.csv")
	@http_json
	def visits (http_receive, request):
		http_response_csv_send (http_receive, visits_rows (), "visits.csv", bom=True)

		return HTTP_JSON_RESPONDED

	@api.get ("/examples.zip")
	@http_json
	def examples (http_receive, request):
		files = ((str (path.relative_to (EXAMPLES)), path) for path in sorted (EXAMPLES.rglob ("*.py")))
		http_response_zip_send (http_receive, files, "examples.zip")

		return HTTP_JSON_RESPONDED

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
