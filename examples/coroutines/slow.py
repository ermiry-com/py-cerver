"""An async handler that calls a slow API: a hundred requests wait at the same time with four threads.

The slow API is in this same file, a server of asyncio that takes two seconds to answer. The route /api/async awaits
it, so its request waits without a thread; the route /api/threads calls it like a handler of today, and takes one of
the four threads of the cerver for those two seconds.

	python3 examples/coroutines/slow.py
	python3 examples/coroutines/slow.py measure     # in another terminal: a hundred requests to each route
"""

import asyncio
import os
import sys
import threading
import time
import urllib.error
import urllib.request

from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver import cerver_end
from cerver import cerver_init
from cerver import cerver_run
from cerver.http import HTTP_STATUS_GATEWAY_TIMEOUT
from cerver.http import HttpError
from cerver.http import http_async
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_json

SERVICE_NAME = "slow"

SERVICE_PORT = int (os.environ.get ("PORT", 8080))
SLOW_PORT = int (os.environ.get ("SLOW_PORT", 8081))

ADDRESS = "127.0.0.1"

THREADS = 4
SLOW_SECONDS = 2
TIMEOUT_SECONDS = 10

MEASURE_REQUESTS = 100
MEASURE_ARGUMENT = "measure"

STATUS_OK = 200

SLOW_RESPONSE = b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\nConnection: close\r\n\r\nslow"
SLOW_REQUEST = b"GET / HTTP/1.1\r\nHost: slow\r\nConnection: close\r\n\r\n"

async def slow_answer (reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
	"""The slow API: it reads the head of a request and answers after two seconds."""
	await reader.readuntil (b"\r\n\r\n")
	await asyncio.sleep (SLOW_SECONDS)

	writer.write (SLOW_RESPONSE)
	await writer.drain ()
	writer.close ()

async def slow_serve () -> None:
	server = await asyncio.start_server (slow_answer, ADDRESS, SLOW_PORT)

	async with server:
		await server.serve_forever ()

async def slow_call () -> str:
	"""Calls the slow API without a thread that waits for it."""
	reader, writer = await asyncio.open_connection (ADDRESS, SLOW_PORT)

	try:
		writer.write (SLOW_REQUEST)
		await writer.drain ()

		response = await reader.read ()

	finally:
		writer.close ()

	return response.rpartition (b"\r\n\r\n")[2].decode ("utf-8")

def measure_request (url: str, statuses: list) -> None:
	try:
		with urllib.request.urlopen (url, timeout=SLOW_SECONDS * MEASURE_REQUESTS) as response:
			statuses.append (response.status)

	except urllib.error.HTTPError as error:
		statuses.append (error.code)

def measure (path: str) -> str:
	"""Sends the requests at the same time, and returns how long the last one took and how many were answered."""
	url = f"http://{ADDRESS}:{SERVICE_PORT}{path}"

	statuses = []
	requests = [threading.Thread (target=measure_request, args=(url, statuses)) for _ in range (MEASURE_REQUESTS)]

	start = time.monotonic ()

	for request in requests:
		request.start ()

	for request in requests:
		request.join ()

	seconds = time.monotonic () - start
	answered = statuses.count (STATUS_OK)

	return f"{seconds:.1f} seconds, {answered} answered and {len (statuses) - answered} rejected by a full cerver"

def main () -> int:
	if (sys.argv[1:] == [MEASURE_ARGUMENT]):
		print (f"{MEASURE_REQUESTS} requests to /api/async: {measure ('/api/async')}")
		print (f"{MEASURE_REQUESTS} requests to /api/threads: {measure ('/api/threads')}")
		return 0

	cerver_init ()

	threading.Thread (target=asyncio.run, args=(slow_serve (), ), daemon=True).start ()

	service = http_cerver_configuration (
		SERVICE_NAME, port=SERVICE_PORT, n_threads=THREADS, handler_type=CERVER_HANDLER_TYPE_EVENTS
	)

	api = http_group (http_cerver_get (service), "api")

	@api.on_startup
	async def started ():
		print (f"The loop of the async handlers runs, with {http_async.n_threads} threads for their responses")

	@api.get ("/async")
	@http_json
	async def summary_async (http_receive, request):
		"""GET /api/async, its thread is free while the slow API answers"""
		try:
			text = await asyncio.wait_for (slow_call (), TIMEOUT_SECONDS)

		# the one of asyncio is the TimeoutError of Python since 3.11
		except asyncio.TimeoutError:
			raise HttpError (HTTP_STATUS_GATEWAY_TIMEOUT, {"error": "The slow API did not answer!"})

		return {"summary": text}

	@api.get ("/threads")
	@http_json
	def summary_threads (http_receive, request):
		"""GET /api/threads, it keeps its thread until the slow API answers"""
		with urllib.request.urlopen (f"http://{ADDRESS}:{SLOW_PORT}/", timeout=TIMEOUT_SECONDS) as response:
			return {"summary": response.read ().decode ("utf-8")}

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
