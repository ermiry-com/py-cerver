"""The connection to MongoDB: one client for the process, its collections and their indexes."""

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.collection import Collection

from config import config, mongo_uri

USERS = "users"
ORGANIZATIONS = "organizations"
MEMBERS = "members"
NOTES = "notes"
ONCE = "once"

state = {"client": None, "database": None}

def db_init (uri: str | None = None, database: str | None = None) -> None:
	"""Connects to MongoDB and creates the indexes, before the service starts.

	Args:
		uri: The URI of the deployment, the one of the configuration by default.
		database: The name of the database, the one of the configuration by default.

	Raises:
		pymongo.errors.PyMongoError: If MongoDB does not answer in MONGO_TIMEOUT milliseconds.
	"""
	# the same limit to find a server and for each operation, a MongoDB that stops answering does not hold a thread
	client = MongoClient (
		uri or mongo_uri (),
		serverSelectionTimeoutMS=config.MONGO_TIMEOUT, timeoutMS=config.MONGO_TIMEOUT
	)

	state["client"] = client
	state["database"] = client[database or config.MONGO_DATABASE]

	db_indexes ()

def db_indexes () -> None:
	"""Creates the indexes of every query of the controllers, a second copy of the service finds them created."""
	db_collection (USERS).create_index ([("email", ASCENDING)], unique=True)

	db_collection (MEMBERS).create_index ([("organization", ASCENDING), ("user", ASCENDING)], unique=True)
	db_collection (MEMBERS).create_index ([("user", ASCENDING)])

	db_collection (NOTES).create_index ([("organization", ASCENDING), ("date", DESCENDING)])
	db_collection (NOTES).create_index ([("expires", ASCENDING)])

	# MongoDB removes the key of a request when its date arrives
	db_collection (ONCE).create_index ([("date", ASCENDING)], expireAfterSeconds=0)

def db_collection (name: str) -> Collection:
	"""Returns a collection of the database of the service."""
	return state["database"][name]

def db_end () -> None:
	"""Closes the connections, after the service stopped."""
	if (state["client"] is not None):
		state["client"].close ()

	state["client"] = None
	state["database"] = None
