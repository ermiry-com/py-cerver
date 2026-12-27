"""Requests that never run twice: where the Idempotency-Key of each one is kept, in the MongoDB of
the service, so every copy of it sees the same keys.

A store has three operations of one key, and each one here is one command that MongoDB runs whole:
two requests with the same key at once can not both reserve it.
"""

import time
from datetime import datetime, timedelta, timezone

from bson.binary import Binary
from pymongo.errors import DuplicateKeyError

from cerver.http import HttpIdempotency, HttpIdempotencyStore
from cerver.http import http_request_get_decoded_json

from db import ONCE, db_collection

# how long the response of a request is kept, in seconds
ONCE_SECONDS = 86400

class MongoStore (HttpIdempotencyStore):
	"""The keys in a collection: the key is the _id, so its unique index is what decides who reserved it."""

	def values (self, value: bytes, seconds: float) -> dict:
		"""What is saved of a key: its value, when it ends, and the date that removes its document."""
		return {
			"value": Binary (value), "expires": time.time () + seconds,
			"date": datetime.now (timezone.utc) + timedelta (seconds=seconds)
		}

	def reserve (self, key: str, value: bytes, seconds: float) -> bytes | None:
		result = None

		# a key that ended is taken again; one that has not ended is not matched, and the insert finds its _id
		try:
			db_collection (ONCE).update_one (
				{"_id": key, "expires": {"$lte": time.time ()}}, {"$set": self.values (value, seconds)}, upsert=True
			)

		except DuplicateKeyError:
			found = db_collection (ONCE).find_one ({"_id": key})
			if (found is None):
				raise RuntimeError ("The key could not be reserved nor read") from None

			# an update that was sent twice finds its own value: the reservation is of who asks
			result = bytes (found["value"])
			if (result == value):
				result = None

		return result

	def complete (self, key: str, reserved: bytes, value: bytes, seconds: float) -> bool:
		updated = db_collection (ONCE).update_one (
			{"_id": key, "value": Binary (reserved)}, {"$set": self.values (value, seconds)}
		)

		# a complete that was sent twice finds its own value
		return bool (updated.matched_count) or bool (
			db_collection (ONCE).count_documents ({"_id": key, "value": Binary (value)}, limit=1)
		)

	def release (self, key: str, reserved: bytes) -> bool:
		return bool (db_collection (ONCE).delete_one ({"_id": key, "value": Binary (reserved)}).deleted_count)

def once_caller (request) -> str | None:
	"""Who a request is of, from its token: it goes inside each key, a client never gets the response of another."""
	decoded = http_request_get_decoded_json (request)
	user = decoded.get ("user") if (decoded) else None

	return user if (isinstance (user, str)) else None

# a request without the header runs as always; with it, a repeated one gets the response of the first
once = HttpIdempotency (MongoStore (), scope=once_caller, ttl=ONCE_SECONDS, required=False)
