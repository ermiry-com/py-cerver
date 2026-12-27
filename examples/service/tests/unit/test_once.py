"""The store of the keys of the requests that never run twice, against MongoDB: it is a unit of the service that
has no cerver, and it needs the database."""

import threading

from once import MongoStore

def test_a_key_is_reserved_once (database):
	store = MongoStore ()

	assert store.reserve ("reserved", b"first", 60) is None
	assert store.reserve ("reserved", b"second", 60) == b"first"

def test_only_one_of_many_reserves (database):
	store, results = MongoStore (), []

	def reserve (index: int) -> None:
		results.append (store.reserve ("many", str (index).encode (), 60))

	threads = [threading.Thread (target=reserve, args=(index,)) for index in range (16)]
	for thread in threads:
		thread.start ()

	for thread in threads:
		thread.join ()

	assert len (results) == 16
	assert results.count (None) == 1
	assert len ({result for result in results if (result is not None)}) == 1

def test_a_reservation_that_is_sent_twice_is_of_who_asks (database):
	store = MongoStore ()

	assert store.reserve ("twice", b"mine", 60) is None
	assert store.reserve ("twice", b"mine", 60) is None

def test_a_key_that_ended_is_reserved_again (database):
	store = MongoStore ()

	assert store.reserve ("ended", b"first", -1) is None
	assert store.reserve ("ended", b"second", 60) is None
	assert store.reserve ("ended", b"third", 60) == b"second"

def test_complete_needs_its_reservation (database):
	store = MongoStore ()
	store.reserve ("complete", b"reserved", 60)

	assert not store.complete ("complete", b"another", b"value", 60)
	assert store.complete ("complete", b"reserved", b"value", 60)
	assert store.complete ("complete", b"reserved", b"value", 60)
	assert store.reserve ("complete", b"later", 60) == b"value"

def test_release_needs_its_reservation (database):
	store = MongoStore ()
	store.reserve ("release", b"reserved", 60)

	assert not store.release ("release", b"another")
	assert store.release ("release", b"reserved")
	assert not store.release ("release", b"reserved")
	assert store.reserve ("release", b"again", 60) is None
