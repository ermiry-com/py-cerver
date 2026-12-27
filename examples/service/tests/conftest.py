"""The fixtures of the tests of the service: its real cerver, and a database of MongoDB only for them.

	MONGO_URI=mongodb://localhost:27017 pytest examples/service/tests

Without MongoDB the integration tests are skipped; with SERVICE_TESTS_REQUIRE_MONGO=1, as in the CI,
they fail, so a run without a database is never a green one.
"""

import os
import secrets
import sys
import tempfile
from pathlib import Path

import pytest

SERVICE = Path (__file__).resolve ().parent.parent

KEY_BYTES = 64

# the key of who operates the service, for its metrics
METRICS_KEY = secrets.token_hex (32)

# before the service is imported: its configuration is read once
key_file = tempfile.NamedTemporaryFile ("w", suffix=".key", delete=False)
key_file.write (secrets.token_hex (KEY_BYTES))
key_file.close ()

os.environ["JWT_KEY_FILE"] = key_file.name
os.environ["MONGO_DATABASE"] = f"notes_tests_{secrets.token_hex (4)}"
os.environ.setdefault ("MONGO_TIMEOUT", "1000")
os.environ["OPENAPI"] = "true"
os.environ["METRICS_KEY"] = METRICS_KEY

# the tests create accounts faster than a client would
os.environ["ACCOUNTS_RATE"] = "10000"
os.environ["ACCOUNTS_BURST"] = "10000"

sys.path.insert (0, str (SERVICE))

from pymongo.errors import PyMongoError

from cerver.testing import HttpTestClient

import db
from main import service_create

PASSWORD = "a long password"

def pytest_sessionfinish (session, exitstatus):
	os.unlink (key_file.name)

@pytest.fixture (scope="session")
def database ():
	"""The database of the run, dropped when it ends."""
	try:
		db.db_init ()
		db.state["client"].admin.command ("ping")

	except PyMongoError:
		db.db_end ()
		if (os.environ.get ("SERVICE_TESTS_REQUIRE_MONGO")):
			pytest.fail ("MongoDB does not answer and SERVICE_TESTS_REQUIRE_MONGO is set")

		pytest.skip ("MongoDB does not answer")

	yield db.state["database"]

	db.state["client"].drop_database (db.state["database"].name)
	db.db_end ()

@pytest.fixture (scope="session")
def client (database):
	"""The service in a free port, with every request through the parser, the token and the routes of cerver."""
	with HttpTestClient (service_create) as test_client:
		yield test_client

@pytest.fixture ()
def account (client):
	"""Returns a function that creates a user and returns the header of its token."""
	def create (name: str) -> dict:
		email = f"{name}-{secrets.token_hex (4)}@example.com"

		created = client.post ("/api/users", json={"email": email, "name": name, "password": PASSWORD})
		assert created.status == 201

		login = client.post ("/api/login", json={"email": email, "password": PASSWORD})
		assert login.status == 200

		return {"email": email, "headers": {"Authorization": login.json ()["token"]}}

	return create

@pytest.fixture ()
def organization (client, account):
	"""An organization with its owner, a member and a reader, and someone who is not in it."""
	owner, member, reader, outsider = account ("owner"), account ("member"), account ("reader"), account ("outsider")

	created = client.post ("/api/organizations", json={"name": "Team"}, headers=owner["headers"])
	assert created.status == 201

	path = f"/api/organizations/{created.json ()['id']}"
	for user, role in ((member, "member"), (reader, "reader")):
		added = client.post (f"{path}/members", json={"email": user["email"], "role": role}, headers=owner["headers"])
		assert added.status == 201

	return {"path": path, "owner": owner, "member": member, "reader": reader, "outsider": outsider}
