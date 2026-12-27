"""The accounts and the login, against the real cerver and MongoDB."""

import pytest

from conftest import PASSWORD

def test_user_create (client, database):
	response = client.post ("/api/users", json={"email": "Ana@Example.com", "name": "Ana", "password": PASSWORD})

	assert response.status == 201
	assert response.json ()["email"] == "ana@example.com"
	assert "password" not in response.json ()

	saved = database["users"].find_one ({"email": "ana@example.com"})
	assert set (saved) == {"_id", "email", "name", "password", "date"}
	assert set (saved["password"]) == {"salt", "hash", "n", "r", "p"}
	assert PASSWORD not in repr (saved)
	assert PASSWORD not in response.text ()

def test_user_create_twice (client, account):
	email = account ("twice")["email"]

	response = client.post ("/api/users", json={"email": email.upper (), "name": "Twice", "password": PASSWORD})

	assert response.status == 409
	assert response.json () == {"error": "Conflict!", "code": 5}

def test_user_create_errors (client):
	response = client.post ("/api/users", json={"email": "not an email", "password": "short"})

	assert response.status == 400
	assert set (response.json ()["errors"]) == {"email", "name", "password"}

@pytest.mark.parametrize ("body", ['["email"]', "7", "not json", '{"email": '])
def test_a_body_that_is_not_an_object (client, body):
	response = client.post ("/api/users", body=body)

	assert response.status == 400
	assert set (response.json ()["errors"]) == {"body"}

def test_a_body_with_thousands_of_levels (client):
	assert client.post ("/api/users", body="[" * 200000).status == 400

def test_a_text_that_can_not_be_encoded (client):
	body = '{"email": "a\\ud800@example.com", "name": "\\ud800", "password": "\\ud800 a long password"}'

	assert client.post ("/api/users", body=body).status == 400
	assert client.post ("/api/login", body=body).status == 400

def test_a_body_over_its_limit (client):
	# only its size is sent: cerver rejects it from the header, and closes before the body would arrive
	headers = {"Content-Length": str ((1 << 20) + 1)}

	assert client.post ("/api/users", headers=headers).status == 413
	assert client.get ("/version", headers=headers).status == 413
	assert client.get ("/api/nothing", headers=headers).status == 413

def test_the_limits_of_an_account (client):
	body = {"email": "limits@example.com", "name": "a" * 65, "password": "a" * 129}

	assert set (client.post ("/api/users", json=body).json ()["errors"]) == {"name", "password"}
	assert "email" in client.post ("/api/users", json={**body, "email": {"$ne": ""}}).json ()["errors"]

def test_login_with_a_wrong_password (client, account):
	email = account ("wrong")["email"]

	wrong = client.post ("/api/login", json={"email": email, "password": "another password"})
	missing = client.post ("/api/login", json={"email": "nobody@example.com", "password": PASSWORD})

	assert wrong.status == 401
	assert missing.status == 401
	assert wrong.json () == missing.json ()

def test_no_token (client):
	assert client.get ("/api/organizations").status == 401

def test_the_document_of_the_service (client):
	document = client.get ("/api/openapi.json").json ()

	note_create = document["paths"]["/api/organizations/{organization}/notes"]["post"]

	assert note_create["operationId"] == "note_create"
	reference = note_create["requestBody"]["content"]["application/json"]["schema"]["$ref"]
	note_input = document["components"]["schemas"][reference.rsplit ("/", 1)[1]]

	assert set (note_input["properties"]) == {"title", "text", "tags", "ttl"}
	assert note_input["required"] == ["title"]

def test_version (client):
	assert client.get ("/version").status == 200
	assert client.get ("/health").status == 404
