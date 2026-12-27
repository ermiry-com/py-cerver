"""The controllers of the notes of an organization: every query has the organization of the path,
after the membership of the caller in it was checked.
"""

import time

from bson import ObjectId

from auth import ROLE_MEMBER, ROLE_OWNER, ROLE_READER, member_require, role_allows
from db import NOTES, db_collection
from errors import SERVICE_ERROR_FORBIDDEN, SERVICE_ERROR_NOT_FOUND, ServiceError, errors_check
from handler import job_reference
from schemas import TAG_MAXIMUM

def note_values (note: dict) -> dict:
	"""The values of a note that a client gets."""
	return {
		"id": str (note["_id"]),
		"organization": str (note["organization"]),
		"author": str (note["author"]),
		"title": note["title"],
		"text": note["text"],
		"tags": note["tags"],
		"date": note["date"]
	}

def tags_check (tags: list) -> None:
	"""Checks each tag of a note: the schema limits how many they are, and each one is a text of any length."""
	errors = {
		f"tags.{index}": f"Field tags.{index} must be between 1 and {TAG_MAXIMUM} characters long."
		for index, tag in enumerate (tags) if (not (1 <= len (tag) <= TAG_MAXIMUM))
	}

	errors_check (errors)

def note_fetch (organization: ObjectId, note: ObjectId) -> dict:
	"""Returns a note of an organization.

	Raises:
		ServiceError: SERVICE_ERROR_NOT_FOUND if the organization does not have it, also when another one does,
			and when it expired and the cleanup has not removed it yet.
	"""
	found = db_collection (NOTES).find_one ({
		"_id": note, "organization": organization, "expires": {"$gt": int (time.time ())}
	})
	if (found is None):
		raise ServiceError (SERVICE_ERROR_NOT_FOUND)

	return found

def notes_list (job: dict) -> dict:
	"""Returns the notes of an organization, the newest ones first."""
	organization = job_reference (job, "organization")
	member_require (job["caller"], organization, ROLE_READER)

	query = {"organization": organization, "expires": {"$gt": int (time.time ())}}
	if (job["query"].tag is not None):
		query["tags"] = job["query"].tag

	notes = db_collection (NOTES).find (query).sort ("date", -1).limit (job["query"].limit)

	return {
		"notes": [note_values (note) for note in notes],
		"count": db_collection (NOTES).count_documents (query)
	}

def note_create (job: dict) -> dict:
	"""Creates a note in an organization, by one of its members."""
	organization = job_reference (job, "organization")
	member_require (job["caller"], organization, ROLE_MEMBER)

	body = job["body"]
	tags_check (body.tags)

	now = int (time.time ())
	note = {
		"organization": organization,
		"author": job["caller"],
		"title": body.title,
		"text": body.text,
		"tags": body.tags,
		"date": now,
		"expires": now + body.ttl
	}

	note["_id"] = db_collection (NOTES).insert_one (note).inserted_id

	return note_values (note)

def note_get (job: dict) -> dict:
	"""Returns a note of an organization."""
	organization = job_reference (job, "organization")
	member_require (job["caller"], organization, ROLE_READER)

	return note_values (note_fetch (organization, job_reference (job, "id")))

def note_delete (job: dict) -> dict:
	"""Deletes a note, by its author or by an owner of its organization."""
	organization = job_reference (job, "organization")
	member = member_require (job["caller"], organization, ROLE_MEMBER)

	note = note_fetch (organization, job_reference (job, "id"))
	if ((note["author"] != job["caller"]) and (not role_allows (member["role"], ROLE_OWNER))):
		raise ServiceError (SERVICE_ERROR_FORBIDDEN)

	db_collection (NOTES).delete_one ({"_id": note["_id"], "organization": organization})

	return {"deleted": str (note["_id"])}

def notes_cleanup () -> int:
	"""Removes the notes that expired, returns how many."""
	return db_collection (NOTES).delete_many ({"expires": {"$lte": int (time.time ())}}).deleted_count
