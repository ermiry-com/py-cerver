# 8. From FastAPI and Flask

<!-- guide-needs: flask fastapi uvicorn curl -->

The same two routes, written three times: a note is created with a title, and it is read by its
id. Each service runs on the same port and gets the same requests, so what changes is in front of
you.

Install the other two and the server of FastAPI, in the versions that this chapter is tested with:

<!-- guide: run -->
```bash
pip install -q -r py-cerver/guide/requirements.txt
```

**Stop each service with Ctrl+C before you start the next one:** the three use the port 8080.

These are the requests, in a file to send them to each one:

<!-- guide: file requests.sh -->
```bash
NOTES=http://localhost:8080/api/notes

body () { curl -s -w ' %{http_code}\n' "$@"; }
status () { curl -s -o /dev/null -w '%{http_code}\n' "$@"; }

body $NOTES -H 'Content-Type: application/json' -d '{"title": "first"}'
body $NOTES/1
status $NOTES/9
status $NOTES/abc
status $NOTES -H 'Content-Type: application/json' -d '{}'
status $NOTES -H 'Content-Type: application/json' -d '["first"]'
```

## Flask

<!-- guide: file flask_app.py -->
```python
from flask import Flask, jsonify, request

app = Flask (__name__)

notes = {}

@app.get ("/api/notes/<int:note_id>")
def note_get (note_id):
	note = notes.get (note_id)
	if (note is None):
		return jsonify (error="Not found!"), 404

	return jsonify (note)

@app.post ("/api/notes")
def note_create ():
	body = request.get_json (silent=True)
	title = body.get ("title") if (isinstance (body, dict)) else None
	if ((not isinstance (title, str)) or (not title) or (len (title) > 128)):
		return jsonify (error="Bad request!"), 400

	note = {"id": len (notes) + 1, "title": title}
	notes[note["id"]] = note

	return jsonify (note), 201
```

<!-- guide: serve -->
```bash
flask --app flask_app run --port 8080
```

<!-- guide: run -->
```bash
bash requests.sh
```

<!-- guide: output -->
```text
{"id":1,"title":"first"}
 201
{"id":1,"title":"first"}
 200
404
404
400
400
```

## FastAPI

<!-- guide: file fastapi_app.py -->
```python
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI ()

notes = {}

class NoteCreate (BaseModel):
	title: str = Field (min_length=1, max_length=128)

@app.get ("/api/notes/{note_id}")
def note_get (note_id: int):
	note = notes.get (note_id)
	if (note is None):
		raise HTTPException (404, "Not found!")

	return note

@app.post ("/api/notes", status_code=201)
def note_create (values: NoteCreate):
	note = {"id": len (notes) + 1, "title": values.title}
	notes[note["id"]] = note

	return note
```

<!-- guide: serve -->
```bash
uvicorn fastapi_app:app --port 8080 --log-level warning
```

<!-- guide: run -->
```bash
bash requests.sh
```

<!-- guide: output -->
```text
{"id":1,"title":"first"} 201
{"id":1,"title":"first"} 200
404
422
422
422
```

## pycerver

<!-- guide: file app.py -->
```python
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_CREATED, HTTP_STATUS_NOT_FOUND
from cerver.http import HttpError, HttpResult
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_handler, http_json
from cerver.http import http_cerver_set_max_body_size, http_cerver_set_not_found_route
from cerver.http import http_request_get_body_json, http_request_get_named_param_string
from cerver.http import validate_body_string

notes = {}

@http_json
def not_found (http_receive, request):
	raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

def register (http_cerver: int) -> None:
	http_cerver_set_not_found_route (http_cerver, http_handler (not_found))
	http_cerver_set_max_body_size (http_cerver, 1 << 16)

	api = http_group (http_cerver, "api/notes")

	@api.get ("/:id<int>")
	@http_json
	def note_get (http_receive, request):
		note = notes.get (int (http_request_get_named_param_string (request, "id")))
		if (note is None):
			raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

		return note

	@api.post ("/")
	@http_json
	def note_create (http_receive, request):
		body = http_request_get_body_json (request)
		if (not isinstance (body, dict)):
			raise HttpError (HTTP_STATUS_BAD_REQUEST, {"error": "Bad request!"})

		errors = {}
		title = validate_body_string (body, "title", errors, max_len=128)
		if (errors):
			raise HttpError (HTTP_STATUS_BAD_REQUEST, {"error": "Bad request!", "errors": errors})

		note = {"id": len (notes) + 1, "title": title}
		notes[note["id"]] = note

		return HttpResult (note, HTTP_STATUS_CREATED)

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration ("notes", port=8080)
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if (__name__ == "__main__"):
	sys.exit (main ())
```

<!-- guide: serve -->
```bash
python3 app.py
```

<!-- guide: run -->
```bash
bash requests.sh
```

<!-- guide: output -->
```text
{"id": 1, "title": "first"} 201
{"id": 1, "title": "first"} 200
404
404
400
400
```

## What changes

| | Flask | FastAPI | pycerver |
|---|---|---|---|
| The application | `Flask (__name__)`, run by a WSGI server | `FastAPI ()`, run by an ASGI server | A cerver that is its own server: `cerver_run ()` |
| A route | `@app.get ("/notes/<int:id>")` | `@app.get ("/notes/{id}")` | `@group.get ("/:id<int>")` in a group with its prefix |
| What a handler gets | Nothing, `request` is a global | Its params, by their types | `(http_receive, request)`, always |
| A param of the path | An argument | An argument | `http_request_get_named_param_string (request, "id")` |
| The body | `request.get_json ()` | A pydantic model | `http_request_get_body_json (request)` |
| Validation | By hand, or a library | The model, answered with 422 | An `HttpSchema` with `@http_body` and `@http_query`, answered with 400; or the validators by hand |
| The document | A library | `/openapi.json`, always | `http_openapi ()`, where you add it |
| What a handler returns | A response, or data with `jsonify` | Its data | Its data with `@http_json`; without it, it sends its response |
| An error | `return ..., 404` or `abort ()` | `raise HTTPException` | `raise HttpError` |
| A path without a route | 404 | 404 | **200 until you set `http_cerver_set_not_found_route ()`** |
| Concurrency | The workers of the WSGI server | An event loop, and a pool for `def` routes | Event loops that read the requests, and a pool of threads for the handlers |
| Tests | `app.test_client ()`, without a socket | `TestClient`, without a socket | `HttpTestClient`, a real cerver in a free port |

What to expect when you move a service:

- **Nothing is injected.** There is no `Depends` and no global `request`: a handler asks the
  request for what it needs. A service usually has one function that builds a dict with all of it
  for its controllers, like [`job_create ()`](../examples/service/handler.py).
- **The 404 is yours.** It is the one line that every service needs and that the other two give
  you. The limit of a body is yours in the three: set it.
- **A validation error is the status that you choose.** FastAPI answers 422 with its own body;
  here the handler raises what its clients expect.
- **The body is parsed when you ask for it,** whatever its `Content-Type` says, but for
  `multipart/form-data`: its route has to ask for it, or the answer is 415. Flask and FastAPI want
  `application/json`.
- **A handler blocks its thread, and that is fine.** Blocking calls like the ones of `pymongo` are
  the normal way; the size of the pool (`n_threads`) is how many requests are answered at once.
- **The process is the server.** There is no `gunicorn` or `uvicorn` in front: the container runs
  `python3 main.py`, and more copies are more containers behind a proxy, as in
  [chapter 6](06-deploy.md).
