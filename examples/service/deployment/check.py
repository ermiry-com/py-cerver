"""Checks a deployment of the service from outside: an account, its token and a note through the proxy.

	python3 examples/service/deployment/check.py http://localhost:8080            # the whole flow
	python3 examples/service/deployment/check.py http://localhost:8080 state.json # saves its token and its note
	python3 examples/service/deployment/check.py http://localhost:8080 state.json # reads the note with that token

The second run with a state proves that a token and a note of before still work, after a copy stopped:
within the hour that both of them live.
"""

import json
import os
import secrets
import sys
import urllib.error
import urllib.request

TIMEOUT = 10

# every read is repeated, so both copies answer some of them
READS = 8

def call (base: str, method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple:
	"""Returns the status and the JSON of a request."""
	request = urllib.request.Request (
		f"{base}{path}", method=method,
		data=json.dumps (body).encode ("utf-8") if (body is not None) else None,
		headers={"Authorization": token} if (token) else {}
	)

	try:
		with urllib.request.urlopen (request, timeout=TIMEOUT) as response:
			return response.status, body_json (response.read ())

	except urllib.error.HTTPError as error:
		return error.code, body_json (error.read ())

def body_json (body: bytes):
	"""Returns the JSON of a body, or its text when the proxy answered instead of the service."""
	try:
		return json.loads (body)

	except ValueError:
		return body.decode ("utf-8", "replace")[:200]

def expect (status: int, result: tuple) -> dict:
	"""Returns the JSON of a response with the expected status, or ends the check."""
	if (result[0] != status):
		sys.exit (f"Expected {status}, got {result[0]}: {result[1]}")

	return result[1]

def state_create (base: str) -> dict:
	"""Creates an account, an organization and a note, and checks that someone else does not see them."""
	# the accounts of a check stay in the deployment: their passwords are random and nobody keeps them
	email, password = f"check-{secrets.token_hex (4)}@example.com", secrets.token_urlsafe (24)
	expect (201, call (base, "POST", "/api/users", {"email": email, "name": "Check", "password": password}))
	token = expect (200, call (base, "POST", "/api/login", {"email": email, "password": password}))["token"]

	organization = expect (201, call (base, "POST", "/api/organizations", {"name": "Check"}, token))["id"]
	note = expect (201, call (base, "POST", f"/api/organizations/{organization}/notes", {"title": "check"}, token))

	other, password = f"other-{secrets.token_hex (4)}@example.com", secrets.token_urlsafe (24)
	expect (201, call (base, "POST", "/api/users", {"email": other, "name": "Other", "password": password}))
	outsider = expect (200, call (base, "POST", "/api/login", {"email": other, "password": password}))["token"]
	expect (404, call (base, "GET", f"/api/organizations/{organization}/notes/{note['id']}", token=outsider))

	expect (401, call (base, "GET", "/api/organizations"))

	return {"token": token, "path": f"/api/organizations/{organization}/notes/{note['id']}"}

def main () -> int:
	if (len (sys.argv) < 2):
		sys.exit (__doc__)

	base = sys.argv[1].rstrip ("/")
	state_file = sys.argv[2] if (len (sys.argv) > 2) else None

	try:
		with open (state_file) as saved:
			state = json.load (saved)

	except (TypeError, FileNotFoundError, ValueError):
		state = state_create (base)
		if (state_file):
			# it has a token: only its owner reads it
			with os.fdopen (os.open (state_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as saved:
				json.dump (state, saved)

	for _ in range (READS):
		expect (200, call (base, "GET", state["path"], token=state["token"]))

	expect (200, call (base, "GET", "/version"))

	print ("The deployment answers")

	return 0

if (__name__ == "__main__"):
	sys.exit (main ())
