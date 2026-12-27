# 4. Authenticate

<!-- guide-needs: mongo pymongo curl jq -->

Two questions, in this order: **who sends the request** (authentication), and **what that user can
do with what it asks for** (permissions). cerver answers the first one before your handler runs;
the second one is yours.

## Passwords and tokens

- **A password is never saved.** What is saved is a hash that is slow on purpose, with a salt of
  its own, so two users with the same password have different hashes. Python has `hashlib.scrypt`.
- **A login answers a token:** a JWT signed with a secret that only the service has. cerver
  validates the signature and the expiration of the token of every request of a group, and
  answers 401 by itself.
- **The secret lives in a file,** outside of the code and of the image. Every copy of the service
  reads the same one, or a token signed by one copy is rejected by the other.

Create the secret:

<!-- guide: run -->
```bash
(umask 077 && head -c 64 /dev/urandom | base64 | tr -d '\n' > jwt.key)
```

The `umask` makes a file that only you can read: whoever reads it can sign a token for any user.

Stop the service of the last chapter, and replace `app.py` with an account, a login and a route
that needs the token:

<!-- guide: file app.py -->
```python
import hashlib
import hmac
import os
import secrets
import sys
import time

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_ROUTE_AUTH_TYPE_BEARER, JWT_ALG_HS256
from cerver.http import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_CONFLICT, HTTP_STATUS_CREATED
from cerver.http import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_UNAUTHORIZED
from cerver.http import HttpError, HttpResult
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_handler, http_json
from cerver.http import http_cerver_set_max_body_size
from cerver.http import http_cerver_set_method_not_allowed, http_cerver_set_not_found_route
from cerver.http import http_cerver_auth_configuration, http_cerver_auth_set_jwt_require_expiration
from cerver.http import http_cerver_auth_set_jwt_issuer, http_cerver_auth_set_jwt_audience
from cerver.http import http_cerver_auth_generate_bearer_jwt, http_cerver_auth_jwt_delete
from cerver.http import http_jwt_create, http_jwt_get_bearer_string
from cerver.http import http_group_set_auth, http_group_set_decode_data_into_json
from cerver.http import http_receive_get_cerver, http_request_get_body_json, http_request_get_decoded_json
from cerver.http import validate_body_string

PASSWORD_MINIMUM = 12
PASSWORD_MAXIMUM = 128

TOKEN_SECONDS = 3600

# who signs the tokens and who they are for
TOKEN_ISSUER = "notes"

BODY_MAXIMUM = 1 << 16

SALT_BYTES = 16
HASH_BYTES = 32

users = {}

def password_scrypt (password: str, salt: bytes) -> bytes:
	return hashlib.scrypt (password.encode ("utf-8"), salt=salt, n=1 << 15, r=8, p=1, maxmem=1 << 26, dklen=HASH_BYTES)

def password_hash (password: str) -> dict:
	salt = secrets.token_bytes (SALT_BYTES)

	return {"salt": salt, "hash": password_scrypt (password, salt)}

def password_check (password: str, saved: dict | None) -> bool:
	# without a user it compares with nothing, so the answer takes as long as a wrong password
	salt = saved["salt"] if (saved) else bytes (SALT_BYTES)
	expected = saved["hash"] if (saved) else bytes (HASH_BYTES)

	return hmac.compare_digest (password_scrypt (password, salt), expected) and (saved is not None)

def token_create (http_cerver: int, email: str) -> str:
	now = int (time.time ())
	http_jwt = http_jwt_create ({
		"user": email, "iss": TOKEN_ISSUER, "aud": TOKEN_ISSUER, "iat": now, "exp": now + TOKEN_SECONDS
	})

	try:
		if (http_cerver_auth_generate_bearer_jwt (http_cerver, http_jwt)):
			raise RuntimeError ("The token could not be signed")

		return http_jwt_get_bearer_string (http_jwt)

	finally:
		http_cerver_auth_jwt_delete (http_jwt)

def credentials (request) -> tuple:
	body = http_request_get_body_json (request)
	if (not isinstance (body, dict)):
		raise HttpError (HTTP_STATUS_BAD_REQUEST, {"error": "Bad request!"})

	errors = {}
	email = validate_body_string (body, "email", errors, max_len=254)
	password = validate_body_string (body, "password", errors, min_len=PASSWORD_MINIMUM, max_len=PASSWORD_MAXIMUM)
	if (errors):
		raise HttpError (HTTP_STATUS_BAD_REQUEST, {"error": "Bad request!", "errors": errors})

	return email.strip ().lower (), password

@http_json
def not_found (http_receive, request):
	raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

def register (http_cerver: int) -> None:
	http_cerver_set_not_found_route (http_cerver, http_handler (not_found))
	http_cerver_set_method_not_allowed (http_cerver, True)
	http_cerver_set_max_body_size (http_cerver, BODY_MAXIMUM)

	public = http_group (http_cerver, "api")

	@public.post ("/users")
	@http_json
	def user_create (http_receive, request):
		email, password = credentials (request)
		if (email in users):
			raise HttpError (HTTP_STATUS_CONFLICT, {"error": "Already exists!"})

		users[email] = password_hash (password)

		return HttpResult ({"email": email}, HTTP_STATUS_CREATED)

	@public.post ("/login")
	@http_json
	def login (http_receive, request):
		email, password = credentials (request)
		if (not password_check (password, users.get (email))):
			raise HttpError (HTTP_STATUS_UNAUTHORIZED, {"error": "Unauthorized!"})

		return {"token": token_create (http_receive_get_cerver (http_receive), email)}

	# cerver validates the token of every route of this group before its handler
	private = http_group (http_cerver, "api/profile")
	http_group_set_auth (private.group, HTTP_ROUTE_AUTH_TYPE_BEARER)
	http_group_set_decode_data_into_json (private.group)

	@private.get ("/")
	@http_json
	def profile (http_receive, request):
		return {"user": http_request_get_decoded_json (request)["user"]}

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration ("notes", port=8080)
	http_cerver = http_cerver_get (service)

	# with HS256 the same secret signs and validates; a token without its expiration, or that
	# another service signed for itself with the same secret, is rejected
	key = os.environ["JWT_KEY_FILE"]
	http_cerver_auth_configuration (http_cerver, JWT_ALG_HS256, key, key)
	http_cerver_auth_set_jwt_require_expiration (http_cerver, True)
	http_cerver_auth_set_jwt_issuer (http_cerver, TOKEN_ISSUER.encode ("utf-8"))
	http_cerver_auth_set_jwt_audience (http_cerver, TOKEN_ISSUER.encode ("utf-8"))

	register (http_cerver)

	result = cerver_run (service)

	cerver_end ()

	return result

if (__name__ == "__main__"):
	sys.exit (main ())
```

<!-- guide: serve -->
```bash
JWT_KEY_FILE=jwt.key python3 app.py
```

Create an account, log in and keep the token. Its value already starts with `Bearer `, the way the
`Authorization` header sends it:

<!-- guide: run -->
```bash
curl -s -o /dev/null http://localhost:8080/api/users -d '{"email": "ana@example.com", "password": "a long password"}'
curl -s http://localhost:8080/api/login -d '{"email": "ana@example.com", "password": "a long password"}' | jq -r .token > token.txt
curl -s http://localhost:8080/api/profile -H "Authorization: $(cat token.txt)"
```

<!-- guide: output -->
```json
{"user": "ana@example.com"}
```

Without a token, with one that was changed, and with a wrong password:

<!-- guide: run -->
```bash
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/profile
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/profile -H "Authorization: $(cat token.txt)x"
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/login -d '{"email": "ana@example.com", "password": "another password"}'
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/login -d '{"email": "nobody@example.com", "password": "a long password"}'
```

<!-- guide: output -->
```text
401
401
401
401
```

The last two are the same answer on purpose: **a login does not tell if the email has an account.**

Two things that this small service does not solve, and that yours has to:

- **The creation of an account does tell:** it answers 409 for an email that already has one. To
  hide that too, it has to answer the same for both and confirm the email with a message.
- **A login needs a limit of attempts.** The hash is slow on purpose, so each attempt costs
  memory and time to the service: without a limit, a few clients that only send logins take all
  its threads. The complete service gives each client a few logins and new accounts in a second,
  with a limiter of cerver, and answers 429 to the rest. **That limit is of each address, not of
  each account:** it slows who guesses a password, and it does not stop one that tries from many
  addresses. A service with accounts worth guessing also counts the failed logins of each one.

## Permissions: the token says who, not what

The token has the id of the user and nothing else. What that user can do is looked for in the
database **in each request,** so a member that was removed loses its access in the next one, not
when its token expires.

The complete service has organizations. A user is a member of some of them, with a role:

| Role | Can |
|---|---|
| `reader` | Read the notes and the members |
| `member` | Also create notes, and delete its own |
| `owner` | Also delete any note, and add and remove members |

Every controller of a route of an organization starts the same way, with
[`member_require ()`](../examples/service/auth.py):

<!-- guide: file permissions.py -->
```python
ROLE_READER = "reader"
ROLE_MEMBER = "member"
ROLE_OWNER = "owner"

# every role can do what the ones before it can
ROLES = (ROLE_READER, ROLE_MEMBER, ROLE_OWNER)

def role_allows (role: str, required: str) -> bool:
	return (role in ROLES) and (ROLES.index (role) >= ROLES.index (required))

def member_require (members: dict, user: str, organization: str, required: str = ROLE_READER) -> str:
	role = members.get ((organization, user))
	if (role is None):
		raise LookupError ("Not found!")

	if (not role_allows (role, required)):
		raise PermissionError ("Forbidden!")

	return role

if (__name__ == "__main__"):
	members = {("team", "ana"): ROLE_OWNER, ("team", "ben"): ROLE_READER}

	print (member_require (members, "ana", "team", ROLE_OWNER))
	print (member_require (members, "ben", "team"))

	for user, required in (("ben", ROLE_MEMBER), ("eva", ROLE_READER)):
		try:
			member_require (members, user, "team", required)

		except (LookupError, PermissionError) as error:
			print (type (error).__name__)
```

<!-- guide: run -->
```bash
python3 permissions.py
```

<!-- guide: output -->
```text
owner
reader
PermissionError
LookupError
```

Two rules that are easy to skip:

- **Someone who is not a member gets 404, not 403.** A 403 would tell that the organization
  exists. The answer is the same one of an id that nobody has.
- **The organization goes in every query.** A note is looked for with its id **and** the
  organization of the path, never by its id alone: with the id alone, a member of one organization
  reads the notes of another one by changing the id.

## The complete service

It needs a MongoDB. For your machine, one in Docker that only listens on localhost:

<!-- guide: script mongo -->
```bash
docker run -d --name notes-mongo -p 127.0.0.1:27017:27017 mongo:7
```

Stop `app.py` with Ctrl+C. Install what the service of the repository needs, and start it with the
same secret:

<!-- guide: serve -->
```bash
pip install -q -r py-cerver/examples/service/requirements.txt
JWT_KEY_FILE=jwt.key python3 py-cerver/examples/service/main.py
```

It finds the MongoDB in `mongodb://localhost:27017`; another one goes in the variable `MONGO_URI`.
Its accounts also have a name, and its errors a code, that [`errors.py`](../examples/service/errors.py)
lists.

Ana creates an organization and a note. Ben has an account but is not a member:

<!-- guide: run -->
```bash
API=http://localhost:8080/api
for name in ana ben; do
	curl -s -o /dev/null $API/users -d "{\"email\": \"$name@example.com\", \"name\": \"$name\", \"password\": \"a long password\"}"
	curl -s $API/login -d "{\"email\": \"$name@example.com\", \"password\": \"a long password\"}" | jq -r .token > $name.txt
done

curl -s $API/organizations -H "Authorization: $(cat ana.txt)" -d '{"name": "Team"}' | jq -r .id > organization.txt
NOTES=$API/organizations/$(cat organization.txt)/notes

curl -s $NOTES -H "Authorization: $(cat ana.txt)" -d '{"title": "first"}' | jq -r .id > note.txt
curl -s -o /dev/null -w '%{http_code}\n' $NOTES/$(cat note.txt) -H "Authorization: $(cat ana.txt)"
curl -s -o /dev/null -w '%{http_code}\n' $NOTES/$(cat note.txt) -H "Authorization: $(cat ben.txt)"
```

<!-- guide: output -->
```text
200
404
```

Ana adds Ben as a reader, which answers 201: now he reads, and he still does not write.

<!-- guide: run -->
```bash
API=http://localhost:8080/api
ORGANIZATION=$API/organizations/$(cat organization.txt)

curl -s -o /dev/null $ORGANIZATION/members -H "Authorization: $(cat ana.txt)" -d '{"email": "ben@example.com", "role": "reader"}'
curl -s -o /dev/null -w '%{http_code}\n' $ORGANIZATION/notes/$(cat note.txt) -H "Authorization: $(cat ben.txt)"
curl -s $ORGANIZATION/notes -H "Authorization: $(cat ben.txt)" -d '{"title": "second"}'
```

<!-- guide: output -->
```text
200
{"error": "Forbidden!", "code": 3}
```

Two things about the members that a service like this one decides:

- **To add a member tells if an email has an account:** it answers 404 for one without it. The
  route has the same limiter as the logins, and it is only for owners.
- **A member is added without being asked,** so it can always leave by itself. A service where
  that is not enough sends an invitation that the account accepts.

Where each piece is:

| File | What it has |
|---|---|
| [`auth.py`](../examples/service/auth.py) | The passwords, the tokens, the roles and `member_require ()` |
| [`handler.py`](../examples/service/handler.py) | The handler of every route: it reads the caller from the token and gives it to the controller |
| [`routes.py`](../examples/service/routes.py) | The public group, with its limiter, and the one that needs a token |
| [`controllers/`](../examples/service/controllers) | Each controller checks the membership first, and then queries with the organization |

Next: [test all of this](05-test.md).
