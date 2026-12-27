"""The controllers of the users: the creation of an account and its login."""

import time

from pymongo.errors import DuplicateKeyError

from auth import password_check, password_hash, token_create
from db import USERS, db_collection
from errors import SERVICE_ERROR_CONFLICT, SERVICE_ERROR_UNAUTHORIZED, ServiceError, errors_check

EMAIL_SEPARATOR = "@"

def user_values (user: dict) -> dict:
	"""The values of a user that a client gets, never what is saved of its password."""
	return {"id": str (user["_id"]), "email": user["email"], "name": user["name"], "date": user["date"]}

def email_clean (email: str) -> str:
	"""Returns an email in lower case, the way it is saved and looked for.

	Raises:
		HttpError: A 400 with the error of the field if it does not have a name and a domain.
	"""
	name, separator, domain = email.strip ().lower ().partition (EMAIL_SEPARATOR)
	if ((not name) or (not separator) or (not domain) or (EMAIL_SEPARATOR in domain)):
		errors_check ({"email": "Field email is invalid."})

	return f"{name}{separator}{domain}"

def user_create (job: dict) -> dict:
	"""Creates an account."""
	body = job["body"]

	user = {
		"email": email_clean (body.email), "name": body.name,
		"password": password_hash (body.password), "date": int (time.time ())
	}

	# the unique index decides, two requests at once can not both find the email free
	try:
		user["_id"] = db_collection (USERS).insert_one (user).inserted_id

	except DuplicateKeyError:
		raise ServiceError (SERVICE_ERROR_CONFLICT) from None

	return user_values (user)

def user_login (job: dict) -> dict:
	"""Answers the token of an account, the same error for an email without one and for a wrong password."""
	body = job["body"]

	user = db_collection (USERS).find_one ({"email": email_clean (body.email)})
	if (not password_check (body.password, user["password"] if (user) else None)):
		raise ServiceError (SERVICE_ERROR_UNAUTHORIZED)

	return {"token": token_create (job["cerver"], user["_id"])}
