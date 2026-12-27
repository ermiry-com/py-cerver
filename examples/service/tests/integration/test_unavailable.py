"""What the service answers when MongoDB does not."""

from pymongo import MongoClient

import db

def test_the_service_without_its_database (client, account, database):
	headers = account ("unavailable")["headers"]
	saved = dict (db.state)

	# a client of a port where nothing listens, in the place of the one of the run
	unavailable = MongoClient ("mongodb://127.0.0.1:9", serverSelectionTimeoutMS=200, timeoutMS=200)
	db.state["client"] = unavailable
	db.state["database"] = unavailable[database.name]

	try:
		response = client.get ("/api/organizations", headers=headers)

		assert response.status == 503
		assert response.json () == {"error": "Service unavailable!", "code": 6}

	finally:
		db.state.update (saved)
		unavailable.close ()

	assert client.get ("/api/organizations", headers=headers).status == 200
