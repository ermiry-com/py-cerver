"""The controllers of the organizations and of their members."""

import time

from pymongo.errors import DuplicateKeyError

from auth import ROLE_OWNER, ROLE_READER, member_require
from db import MEMBERS, ORGANIZATIONS, USERS, db_collection
from controllers.users import email_clean
from errors import SERVICE_ERROR_CONFLICT, SERVICE_ERROR_NOT_FOUND, ServiceError
from handler import job_reference

# how many organizations of a user are listed
ORGANIZATIONS_MAXIMUM = 100
MEMBERS_MAXIMUM = 100

def organization_values (organization: dict, role: str) -> dict:
	"""The values of an organization that one of its members gets, with its own role."""
	return {
		"id": str (organization["_id"]), "name": organization["name"],
		"role": role, "date": organization["date"]
	}

def member_values (member: dict) -> dict:
	"""The values of a member that the other ones get."""
	return {"user": str (member["user"]), "role": member["role"], "date": member["date"]}

def organization_create (job: dict) -> dict:
	"""Creates an organization, its creator is its first owner."""
	now = int (time.time ())
	organization = {"name": job["body"].name, "date": now}
	organization["_id"] = db_collection (ORGANIZATIONS).insert_one (organization).inserted_id

	# an organization without its owner would be one that nobody can reach
	try:
		db_collection (MEMBERS).insert_one ({
			"organization": organization["_id"], "user": job["caller"], "role": ROLE_OWNER, "date": now
		})

	except Exception:
		db_collection (ORGANIZATIONS).delete_one ({"_id": organization["_id"]})
		raise

	return organization_values (organization, ROLE_OWNER)

def organizations_list (job: dict) -> dict:
	"""Returns the organizations of who asks, with its role in each one."""
	members = list (db_collection (MEMBERS).find ({"user": job["caller"]}).limit (ORGANIZATIONS_MAXIMUM))
	roles = {member["organization"]: member["role"] for member in members}

	organizations = db_collection (ORGANIZATIONS).find ({"_id": {"$in": list (roles)}}).sort ("date", -1)

	return {
		"organizations": [
			organization_values (organization, roles[organization["_id"]]) for organization in organizations
		]
	}

def members_list (job: dict) -> dict:
	"""Returns the members of an organization."""
	organization = job_reference (job, "organization")
	member_require (job["caller"], organization, ROLE_READER)

	members = db_collection (MEMBERS).find ({"organization": organization}).sort ("date", 1).limit (MEMBERS_MAXIMUM)

	return {"members": [member_values (member) for member in members]}

def member_add (job: dict) -> dict:
	"""Adds an account to an organization with a role, only by an owner.

	Its answer tells if an email has an account, and the account is not asked: the route has the limiter of the
	accounts, and a member can leave. A service where that is not enough sends an invitation that is accepted.
	"""
	organization = job_reference (job, "organization")
	member_require (job["caller"], organization, ROLE_OWNER)

	user = db_collection (USERS).find_one ({"email": email_clean (job["body"].email)})
	if (user is None):
		raise ServiceError (SERVICE_ERROR_NOT_FOUND)

	member = {"organization": organization, "user": user["_id"], "role": job["body"].role, "date": int (time.time ())}

	try:
		db_collection (MEMBERS).insert_one (member)

	except DuplicateKeyError:
		raise ServiceError (SERVICE_ERROR_CONFLICT) from None

	return member_values (member)

def member_remove (job: dict) -> dict:
	"""Removes a member of an organization: an owner removes anyone, and a member leaves by itself. Never its last owner."""
	organization = job_reference (job, "organization")
	user = job_reference (job, "user")

	# nobody asked a member if it wanted to be one: it can always leave
	member_require (job["caller"], organization, ROLE_READER if (user == job["caller"]) else ROLE_OWNER)

	query = {"organization": organization, "user": user}

	# its token still validates, and its next request finds no membership
	member = db_collection (MEMBERS).find_one_and_delete (query)
	if (member is None):
		raise ServiceError (SERVICE_ERROR_NOT_FOUND)

	# counted after it is removed: two owners that remove each other at once both find none, and both stay
	owners = db_collection (MEMBERS).count_documents ({"organization": organization, "role": ROLE_OWNER}, limit=1)
	if ((member["role"] == ROLE_OWNER) and (not owners)):
		db_collection (MEMBERS).insert_one (member)
		raise ServiceError (SERVICE_ERROR_CONFLICT)

	return {"removed": str (member["user"])}
