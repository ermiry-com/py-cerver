"""The passwords and the roles, without MongoDB and without a cerver."""

import pytest
from bson import ObjectId

from auth import ROLE_MEMBER, ROLE_OWNER, ROLE_READER
from auth import caller_get, password_check, password_hash, password_scrypt, role_allows
from errors import SERVICE_ERROR_UNAUTHORIZED, ServiceError

PASSWORD = "a long password"

def test_a_password_is_not_saved ():
	saved = password_hash (PASSWORD)

	assert PASSWORD not in repr (saved)
	assert set (saved) == {"salt", "hash", "n", "r", "p"}

def test_a_hash_with_the_cost_of_before_still_matches ():
	salt = bytes (16)
	saved = {"salt": salt, "hash": password_scrypt (PASSWORD, salt, n=1 << 14), "n": 1 << 14, "r": 8, "p": 1}

	assert password_check (PASSWORD, saved)

def test_two_hashes_of_a_password_are_different ():
	assert password_hash (PASSWORD)["hash"] != password_hash (PASSWORD)["hash"]

def test_the_password_matches ():
	assert password_check (PASSWORD, password_hash (PASSWORD))

def test_another_password_does_not_match ():
	assert not password_check ("another password", password_hash (PASSWORD))

def test_nothing_matches_without_a_user ():
	assert not password_check (PASSWORD, None)
	assert not password_check ("", None)

@pytest.mark.parametrize ("role, required, allowed", [
	(ROLE_OWNER, ROLE_READER, True),
	(ROLE_OWNER, ROLE_OWNER, True),
	(ROLE_MEMBER, ROLE_MEMBER, True),
	(ROLE_MEMBER, ROLE_OWNER, False),
	(ROLE_READER, ROLE_MEMBER, False),
	("admin", ROLE_READER, False)
])
def test_roles (role, required, allowed):
	assert role_allows (role, required) is allowed

def test_the_caller_of_a_token ():
	user = ObjectId ()

	assert caller_get ({"user": str (user)}) == user

@pytest.mark.parametrize ("decoded", [None, {}, {"user": 7}, {"user": "not an id"}, {"username": "ana"}])
def test_a_token_of_another_service_has_no_caller (decoded):
	with pytest.raises (ServiceError) as raised:
		caller_get (decoded)

	assert raised.value.code == SERVICE_ERROR_UNAUTHORIZED
