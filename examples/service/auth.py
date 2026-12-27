"""Who sends a request and what it can do: passwords, tokens and the role of a user in an organization."""

import hashlib
import hmac
import secrets
import time

from bson import ObjectId

from cerver.http import http_cerver_auth_generate_bearer_jwt, http_cerver_auth_jwt_delete
from cerver.http import http_jwt_create, http_jwt_get_bearer_string

from config import config
from db import MEMBERS, db_collection
from errors import SERVICE_ERROR_FORBIDDEN, SERVICE_ERROR_NOT_FOUND, SERVICE_ERROR_UNAUTHORIZED
from errors import ServiceError

ROLE_READER = "reader"
ROLE_MEMBER = "member"
ROLE_OWNER = "owner"

# every role can do what the ones before it can
ROLES = (ROLE_READER, ROLE_MEMBER, ROLE_OWNER)

SALT_BYTES = 16
HASH_BYTES = 32

# the cost of scrypt: 2^15 iterations with blocks of 8, 32 MB for each hash
SCRYPT_N = 1 << 15
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_MEMORY = 1 << 26

TEXT_ENCODING = "utf-8"

# what a login of an email without a user is compared with, so it takes as long as a wrong password
PLACEHOLDER_SALT = secrets.token_bytes (SALT_BYTES)

def password_scrypt (password: str, salt: bytes, n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P) -> bytes:
	"""Returns the hash of a password with a salt and a cost."""
	return hashlib.scrypt (
		password.encode (TEXT_ENCODING), salt=salt, n=n, r=r, p=p, maxmem=SCRYPT_MEMORY, dklen=HASH_BYTES
	)

def password_hash (password: str) -> dict:
	"""Returns what is saved of a password: a new salt, its hash and their cost, never the password.

	The cost is saved with each hash, so it can be raised later without the hashes of before.
	"""
	salt = secrets.token_bytes (SALT_BYTES)

	return {"salt": salt, "hash": password_scrypt (password, salt), "n": SCRYPT_N, "r": SCRYPT_R, "p": SCRYPT_P}

def password_check (password: str, saved: dict | None) -> bool:
	"""Returns if a password is the one that was saved, in the same time when there is nothing saved."""
	if (saved):
		actual = password_scrypt (password, bytes (saved["salt"]), saved["n"], saved["r"], saved["p"])
		expected = bytes (saved["hash"])

	else:
		actual = password_scrypt (password, PLACEHOLDER_SALT)
		expected = bytes (HASH_BYTES)

	matches = hmac.compare_digest (actual, expected)

	return matches and (saved is not None)

def token_create (http_cerver: int, user: ObjectId) -> str:
	"""Returns the bearer token of a user, signed with the key of the cerver and with its expiration.

	Args:
		http_cerver: The HttpCerver that signs it.
		user: The id of the user.

	Raises:
		RuntimeError: If the cerver could not sign it.
	"""
	now = int (time.time ())
	http_jwt = http_jwt_create ({
		"user": str (user), "iss": config.TOKEN_ISSUER, "aud": config.TOKEN_AUDIENCE,
		"iat": now, "exp": now + config.TOKEN_SECONDS
	})

	try:
		if (http_cerver_auth_generate_bearer_jwt (http_cerver, http_jwt)):
			raise RuntimeError ("The token could not be signed")

		token = http_jwt_get_bearer_string (http_jwt)

	finally:
		http_cerver_auth_jwt_delete (http_jwt)

	return token

def caller_get (decoded: dict | None) -> ObjectId:
	"""Returns the id of the user of a validated token.

	Args:
		decoded: The values of the token, that cerver already validated.

	Raises:
		ServiceError: SERVICE_ERROR_UNAUTHORIZED if the token is not one of this service.
	"""
	user = decoded.get ("user") if (decoded) else None
	if ((not isinstance (user, str)) or (not ObjectId.is_valid (user))):
		raise ServiceError (SERVICE_ERROR_UNAUTHORIZED)

	return ObjectId (user)

def role_allows (role: str, required: str) -> bool:
	"""Returns if a role can do what another one can."""
	return (role in ROLES) and (ROLES.index (role) >= ROLES.index (required))

def member_require (user: ObjectId, organization: ObjectId, required: str = ROLE_READER) -> dict:
	"""Returns the membership of a user in an organization, with at least a role.

	Args:
		user: The id of the user of the request.
		organization: The id of the organization of the path.
		required: The role that the action needs.

	Raises:
		ServiceError: SERVICE_ERROR_NOT_FOUND for someone who is not a member, so the answer does not tell which
			organizations exist; SERVICE_ERROR_FORBIDDEN for a member without the role.
	"""
	member = db_collection (MEMBERS).find_one ({"organization": organization, "user": user})
	if (member is None):
		raise ServiceError (SERVICE_ERROR_NOT_FOUND)

	if (not role_allows (member["role"], required)):
		raise ServiceError (SERVICE_ERROR_FORBIDDEN)

	return member
