"""The notes of an organization and who can do what, against the real cerver and MongoDB."""

import threading

import pytest
from bson import ObjectId

from conftest import METRICS_KEY
from controllers import notes

def note_create (client, organization, user: str = "member", **values) -> dict:
	response = client.post (
		f"{organization['path']}/notes", json={"title": "first", **values}, headers=organization[user]["headers"]
	)
	assert response.status == 201

	return response.json ()

def test_organizations_of_the_caller (client, organization):
	owner = client.get ("/api/organizations", headers=organization["owner"]["headers"]).json ()
	outsider = client.get ("/api/organizations", headers=organization["outsider"]["headers"]).json ()

	assert [(one["name"], one["role"]) for one in owner["organizations"]] == [("Team", "owner")]
	assert outsider == {"organizations": []}

def test_note_create_and_get (client, organization):
	note = note_create (client, organization, tags=["a"])

	response = client.get (f"{organization['path']}/notes/{note['id']}", headers=organization["reader"]["headers"])

	assert response.status == 200
	assert response.json () == note
	assert "expires" not in note

def test_notes_list_by_tag (client, organization):
	note_create (client, organization, tags=["a"])
	note_create (client, organization, tags=["b"])

	response = client.get (f"{organization['path']}/notes?tag=a", headers=organization["reader"]["headers"])

	assert response.json ()["count"] == 1
	assert response.json ()["notes"][0]["tags"] == ["a"]

def test_note_create_errors (client, organization):
	response = client.post (
		f"{organization['path']}/notes", json={"tags": 7}, headers=organization["member"]["headers"]
	)

	assert response.status == 400
	assert set (response.json ()["errors"]) == {"title", "tags"}

def test_a_reader_does_not_write (client, organization):
	response = client.post (
		f"{organization['path']}/notes", json={"title": "first"}, headers=organization["reader"]["headers"]
	)

	assert response.status == 403

def test_an_outsider_gets_what_a_missing_organization_answers (client, organization):
	note = note_create (client, organization)
	headers = organization["outsider"]["headers"]

	missing = client.get (f"/api/organizations/{ObjectId ()}/notes", headers=headers)

	for response in (
		client.get (f"{organization['path']}/notes", headers=headers),
		client.get (f"{organization['path']}/notes/{note['id']}", headers=headers),
		client.post (f"{organization['path']}/notes", json={"title": "first"}, headers=headers),
		client.delete (f"{organization['path']}/notes/{note['id']}", headers=headers),
		client.get (f"{organization['path']}/members", headers=headers),
		client.post (f"{organization['path']}/members", json={"email": organization["outsider"]["email"], "role": "owner"}, headers=headers),
		client.delete (f"{organization['path']}/members/{ObjectId ()}", headers=headers)
	):
		assert response.status == 404
		assert response.json () == missing.json ()

def test_a_note_of_another_organization (client, organization, account):
	note = note_create (client, organization)

	other = account ("other")
	created = client.post ("/api/organizations", json={"name": "Other"}, headers=other["headers"]).json ()

	path = f"/api/organizations/{created['id']}/notes"

	assert client.get (f"{path}/{note['id']}", headers=other["headers"]).status == 404
	assert client.delete (f"{path}/{note['id']}", headers=other["headers"]).status == 404
	assert client.get (path, headers=other["headers"]).json () == {"notes": [], "count": 0}

	# and it is still there for its organization
	assert client.get (f"{organization['path']}/notes/{note['id']}", headers=organization["owner"]["headers"]).status == 200

def test_note_delete_by_its_author_or_an_owner (client, organization, account):
	path = organization["path"]
	second = account ("second")
	client.post (f"{path}/members", json={"email": second["email"], "role": "member"}, headers=organization["owner"]["headers"])

	first, other = note_create (client, organization), note_create (client, organization)

	assert client.delete (f"{path}/notes/{first['id']}", headers=second["headers"]).status == 403
	assert client.delete (f"{path}/notes/{first['id']}", headers=organization["member"]["headers"]).status == 200
	assert client.delete (f"{path}/notes/{other['id']}", headers=organization["owner"]["headers"]).status == 200
	assert client.get (f"{path}/notes/{first['id']}", headers=organization["owner"]["headers"]).status == 404

def test_a_reader_does_not_delete (client, organization):
	note = note_create (client, organization)

	response = client.delete (f"{organization['path']}/notes/{note['id']}", headers=organization["reader"]["headers"])

	assert response.status == 403

@pytest.mark.parametrize ("values", [
	{"title": "a" * 129},
	{"text": "a" * 4097},
	{"tags": ["a"] * 17},
	{"tags": ["a" * 33]},
	{"tags": [""]},
	{"tags": [1]},
	{"tags": [{"$ne": 1}]},
	{"tags": "a,b"},
	{"ttl": 0},
	{"ttl": 86401},
	{"ttl": "60"},
	{"color": "red"}
], ids=lambda values: next (iter (values)))
def test_the_limits_of_a_note (client, organization, values):
	response = client.post (
		f"{organization['path']}/notes", json={"title": "first", **values}, headers=organization["member"]["headers"]
	)

	assert response.status == 400
	# the error of an item of a list has its place, like tags.0
	assert {path.split (".")[0] for path in response.json ()["errors"]} == set (values)

@pytest.mark.parametrize ("query", ["limit=0", "limit=101", f"tag={'a' * 33}"])
def test_the_limits_of_a_list (client, organization, query):
	response = client.get (f"{organization['path']}/notes?{query}", headers=organization["reader"]["headers"])

	assert response.status == 400

def test_a_removed_member_loses_its_access_with_the_same_token (client, organization, database):
	path, owner, member = organization["path"], organization["owner"]["headers"], organization["member"]["headers"]
	user = database["users"].find_one ({"email": organization["member"]["email"]})["_id"]
	other = database["users"].find_one ({"email": organization["reader"]["email"]})["_id"]

	assert client.delete (f"{path}/members/{other}", headers=member).status == 403
	assert client.get (f"{path}/notes", headers=member).status == 200

	assert client.delete (f"{path}/members/{user}", headers=owner).status == 200
	assert client.get (f"{path}/notes", headers=member).status == 404
	assert client.delete (f"{path}/members/{user}", headers=owner).status == 404

def test_a_member_leaves_by_itself_and_removes_nobody_else (client, organization, database):
	path, reader = organization["path"], organization["reader"]["headers"]
	users = {name: database["users"].find_one ({"email": organization[name]["email"]})["_id"] for name in ("reader", "member")}

	assert client.delete (f"{path}/members/{users['member']}", headers=reader).status == 403
	assert client.delete (f"{path}/members/{users['reader']}", headers=reader).status == 200
	assert client.get (f"{path}/notes", headers=reader).status == 404

def test_an_email_without_an_account_is_not_added (client, organization):
	response = client.post (
		f"{organization['path']}/members", json={"email": "nobody@example.com", "role": "reader"},
		headers=organization["owner"]["headers"]
	)

	assert response.status == 404

def test_two_owners_that_remove_each_other_leave_one (client, organization, database):
	path, owner, second = organization["path"], organization["owner"], organization["member"]
	organization_id = ObjectId (path.rsplit ("/", 1)[1])
	database["members"].update_one (
		{"organization": organization_id, "user": database["users"].find_one ({"email": second["email"]})["_id"]},
		{"$set": {"role": "owner"}}
	)

	users = [database["users"].find_one ({"email": user["email"]})["_id"] for user in (owner, second)]
	statuses = []

	def remove (headers: dict, user) -> None:
		statuses.append (client.delete (f"{path}/members/{user}", headers=headers).status)

	threads = [
		threading.Thread (target=remove, args=(owner["headers"], users[1])),
		threading.Thread (target=remove, args=(second["headers"], users[0]))
	]
	for thread in threads:
		thread.start ()

	for thread in threads:
		thread.join ()

	assert len (statuses) == 2
	assert database["members"].count_documents ({"organization": organization_id, "role": "owner"}) >= 1

def test_the_last_owner_is_not_removed (client, organization, database):
	user = database["users"].find_one ({"email": organization["owner"]["email"]})["_id"]

	response = client.delete (f"{organization['path']}/members/{user}", headers=organization["owner"]["headers"])

	assert response.status == 409
	assert client.get (organization["path"] + "/notes", headers=organization["owner"]["headers"]).status == 200

def test_a_member_that_exists_keeps_its_role (client, organization):
	path, owner = f"{organization['path']}/members", organization["owner"]["headers"]

	assert client.post (path, json={"email": organization["reader"]["email"], "role": "owner"}, headers=owner).status == 409

	roles = sorted (member["role"] for member in client.get (path, headers=owner).json ()["members"])
	assert roles == ["member", "owner", "reader"]

def test_only_an_owner_adds_members (client, organization):
	path = f"{organization['path']}/members"
	body = {"email": organization["outsider"]["email"], "role": "reader"}

	assert client.post (path, json=body, headers=organization["member"]["headers"]).status == 403
	assert client.post (path, json={**body, "role": "admin"}, headers=organization["owner"]["headers"]).status == 400
	assert client.post (path, json=body, headers=organization["owner"]["headers"]).status == 201
	assert client.post (path, json=body, headers=organization["owner"]["headers"]).status == 409

def test_an_id_that_is_not_one (client, organization):
	response = client.get (f"{organization['path']}/notes/not-an-id", headers=organization["owner"]["headers"])

	assert response.status == 404
	assert response.json () == {"error": "Not found!", "code": 4}

def test_a_path_without_a_route (client, organization):
	headers = organization["owner"]["headers"]

	assert client.get ("/api/nothing").status == 404
	assert client.get (f"{organization['path']}/nothing", headers=headers).status == 404
	assert client.put (f"{organization['path']}/notes", headers=headers).status == 405

def test_an_expired_note_is_not_served_before_its_cleanup (client, organization, database):
	note = note_create (client, organization, tags=["old"])
	database["notes"].update_one ({"_id": ObjectId (note["id"])}, {"$set": {"expires": 0}})

	headers = organization["owner"]["headers"]

	assert client.get (f"{organization['path']}/notes/{note['id']}", headers=headers).status == 404
	assert client.get (f"{organization['path']}/notes?tag=old", headers=headers).json ()["count"] == 0

def test_expired_notes_are_removed (client, organization, database):
	note = note_create (client, organization, ttl=1)
	database["notes"].update_one ({"_id": ObjectId (note["id"])}, {"$set": {"expires": 0}})

	assert notes.notes_cleanup () >= 1
	assert database["notes"].find_one ({"_id": ObjectId (note["id"])}) is None
	assert client.get (f"{organization['path']}/notes/{note['id']}", headers=organization["owner"]["headers"]).status == 404

def test_a_note_that_is_sent_twice_is_created_once (client, organization, database):
	path, member = f"{organization['path']}/notes", organization["member"]["headers"]
	headers = {**member, "Idempotency-Key": "first"}

	first = client.post (path, json={"title": "once"}, headers=headers)
	again = client.post (path, json={"title": "once"}, headers=headers)

	assert first.status == again.status == 201
	assert first.json () == again.json ()
	assert database["notes"].count_documents ({"title": "once"}) == 1

	# the same key with other data is not the same request, and without a key there is no protection
	assert client.post (path, json={"title": "another"}, headers=headers).status == 422
	assert client.post (path, json={"title": "once"}, headers=member).status == 201
	assert database["notes"].count_documents ({"title": "once"}) == 2

def test_a_key_is_of_its_caller (client, organization, database):
	path = f"{organization['path']}/notes"
	body = {"title": "shared key"}

	first = client.post (path, json=body, headers={**organization["member"]["headers"], "Idempotency-Key": "shared"})
	other = client.post (path, json=body, headers={**organization["owner"]["headers"], "Idempotency-Key": "shared"})
	reader = client.post (path, json=body, headers={**organization["reader"]["headers"], "Idempotency-Key": "shared"})

	assert first.status == other.status == 201
	assert first.json ()["id"] != other.json ()["id"]
	assert first.json ()["author"] != other.json ()["author"]
	assert reader.status == 403

def test_a_note_that_was_not_valid_can_be_sent_again_with_its_key (client, organization):
	path = f"{organization['path']}/notes"
	headers = {**organization["member"]["headers"], "Idempotency-Key": "corrected"}

	assert client.post (path, json={"title": ""}, headers=headers).status == 400
	assert client.post (path, json={"title": "corrected"}, headers=headers).status == 201

ADMIN_ROUTES = ["metrics", "info", "stats", "stats/filesystems", "stats/workers"]

def test_the_metrics_of_the_service (client):
	response = client.get ("/api/cerver/metrics", headers={"X-Metrics-Key": METRICS_KEY})

	assert response.status == 200
	assert response.headers["Content-Type"].startswith ("text/plain")
	assert 'cerver_http_responses_total{code="201"}' in response.text ()
	assert "cerver_thpool_threads_working" in response.text ()
	assert 'cerver_http_limiter_limited_total{limiter="accounts"}' in response.text ()

@pytest.mark.parametrize ("route", ADMIN_ROUTES)
def test_every_admin_route_needs_the_key_of_who_operates_the_service (client, account, route):
	path = f"/api/cerver/{route}"
	token = account ("operator")["headers"]

	assert client.get (path, headers={"X-Metrics-Key": METRICS_KEY}).status == 200

	for headers in (
		{}, token, {"X-Metrics-Key": ""}, {"X-Metrics-Key": "a" * 64},
		{"X-Metrics-Key": METRICS_KEY[:-1]}, {"X-Metrics-Key": METRICS_KEY + "a"}, {"Authorization": METRICS_KEY}
	):
		assert client.get (path, headers=headers).status == 401, headers
		assert client.head (path, headers=headers).status == 401, headers

def test_the_admin_routes_are_only_under_the_group_of_the_api (client):
	headers = {"X-Metrics-Key": METRICS_KEY}

	for path in ("/metrics", "/cerver/metrics", "/version/cerver/metrics", "/api/users/cerver/metrics"):
		assert client.get (path, headers=headers).status == 404, path

	assert client.get ("/api/openapi.json").status == 200
	assert "cerver" not in client.get ("/api/openapi.json").text ()
