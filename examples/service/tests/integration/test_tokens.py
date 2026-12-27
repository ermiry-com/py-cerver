"""What the service accepts as a token: tests sign their own with the key of the run, and with another one."""

import base64
import hashlib
import hmac
import json
import time

import pytest
from bson import ObjectId

from config import config

PRIVATE_ROUTES = [
	("GET", "/api/organizations"),
	("POST", "/api/organizations"),
	("GET", "/api/organizations/{id}/members"),
	("POST", "/api/organizations/{id}/members"),
	("DELETE", "/api/organizations/{id}/members/{id}"),
	("GET", "/api/organizations/{id}/notes"),
	("POST", "/api/organizations/{id}/notes"),
	("GET", "/api/organizations/{id}/notes/{id}"),
	("DELETE", "/api/organizations/{id}/notes/{id}")
]

def encode (value: bytes) -> str:
	return base64.urlsafe_b64encode (value).rstrip (b"=").decode ()

def token_sign (values: dict, key: bytes | None = None, algorithm: str = "HS256") -> str:
	"""Returns a bearer token with any values, signed like the service does or with another key."""
	if (key is None):
		with open (config.JWT_KEY_FILE, "rb") as key_file:
			key = key_file.read ()

	content = f"{encode (json.dumps ({'alg': algorithm, 'typ': 'JWT'}).encode ())}.{encode (json.dumps (values).encode ())}"
	signature = hmac.new (key, content.encode (), hashlib.sha256).digest () if (algorithm != "none") else b""

	return f"Bearer {content}.{encode (signature)}"

def token_values (**changes) -> dict:
	now = int (time.time ())
	values = {
		"user": str (ObjectId ()), "iss": config.TOKEN_ISSUER, "aud": config.TOKEN_AUDIENCE,
		"iat": now, "exp": now + 60
	}
	values.update (changes)

	return {key: value for key, value in values.items () if (value is not None)}

def status (client, token: str) -> int:
	return client.get ("/api/organizations", headers={"Authorization": token}).status

def test_a_token_signed_by_the_test_is_accepted (client):
	assert status (client, token_sign (token_values ())) == 200

@pytest.mark.parametrize ("changes", [
	{"exp": int (time.time ()) - 60},
	{"exp": None},
	{"iss": "another"},
	{"iss": None},
	{"aud": "another"},
	{"aud": None},
	{"user": "not an id"},
	{"user": None}
], ids=lambda changes: "-".join (f"{key}={value}" for key, value in changes.items ()))
def test_a_token_with_other_values_is_rejected (client, changes):
	assert status (client, token_sign (token_values (**changes))) == 401

def test_a_token_signed_with_another_key_is_rejected (client):
	assert status (client, token_sign (token_values (), key=b"another key" * 8)) == 401

def test_a_token_without_a_signature_is_rejected (client):
	assert status (client, token_sign (token_values (), algorithm="none")) == 401

def test_a_changed_signature_is_rejected (client, account):
	token = account ("changed")["headers"]["Authorization"]
	content, signature = token.rsplit (".", 1)
	changed = ("A" if (signature[8] != "A") else "B").join ((signature[:8], signature[9:]))

	assert status (client, token) == 200
	assert status (client, f"{content}.{changed}") == 401

@pytest.mark.parametrize ("method, path", PRIVATE_ROUTES)
def test_every_route_of_an_organization_needs_a_token (client, method, path):
	response = client.request (method, path.format (id=ObjectId ()), json={})

	assert response.status == 401
