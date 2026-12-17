"""The service of the remote authentication of the e2e tier, started by the tests as a subprocess.

A plain HTTP/1.1 server of python, without cerver, that keeps its connections: it answers 200 to a request with
its token and 401 to any other one, so the cerver of e2e/authentication.py decides with what it answers. It counts
the requests that it verified and the connections that it accepted, and GET /verified answers both as JSON.

Usage: service.py <port>
"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SERVICE_ADDRESS = "127.0.0.1"

VERIFY_PATH = "/verify"
VERIFIED_PATH = "/verified"

TOKEN = "Bearer remote-token"

ACCEPTED_STATUS = 200
REJECTED_STATUS = 401
NOT_FOUND_STATUS = 404

CONTENT_TYPE = "text/plain"

verified_lock = threading.Lock ()
verified = {"requests": 0, "connections": 0}

class ServiceHandler (BaseHTTPRequestHandler):

	# the connections are kept, like the ones that a thread of cerver reuses
	protocol_version = "HTTP/1.1"

	def _answer (self, status: int, body: bytes) -> None:
		self.send_response (status)
		self.send_header ("Content-Type", CONTENT_TYPE)
		self.send_header ("Content-Length", str (len (body)))
		self.end_headers ()
		self.wfile.write (body)

	def setup (self) -> None:
		super ().setup ()

		with verified_lock:
			verified["connections"] += 1

	def _verify (self) -> None:
		with verified_lock:
			verified["requests"] += 1

		accepted = (self.headers.get ("Authorization") == TOKEN)
		self._answer (ACCEPTED_STATUS if (accepted) else REJECTED_STATUS, b"")

	def _verified (self) -> None:
		with verified_lock:
			counts = dict (verified)

		self._answer (ACCEPTED_STATUS, json.dumps (counts).encode ("utf-8"))

	def do_GET (self) -> None:
		if (self.path == VERIFY_PATH):
			self._verify ()

		elif (self.path == VERIFIED_PATH):
			self._verified ()

		else:
			self._answer (NOT_FOUND_STATUS, b"")

	def log_message (self, format, *args) -> None:
		sys.stdout.write ("service: " + (format % args) + "\n")

def main (port: int) -> int:
	server = ThreadingHTTPServer ((SERVICE_ADDRESS, port), ServiceHandler)
	server.daemon_threads = True

	try:
		server.serve_forever ()

	except KeyboardInterrupt:
		pass

	server.server_close ()

	return 0

if __name__ == "__main__":
	sys.exit (main (int (sys.argv[1])))
