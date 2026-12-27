# 2. The first route

<!-- guide-needs: curl -->

A service of pycerver is a cerver with an HTTP tree of groups and routes. This chapter writes one
with three routes, in a single file.

## A service that answers

Create `app.py`. The code of pycerver is indented with tabs: keep them when you copy it, a file
with tabs and spaces mixed does not run.

<!-- guide: file app.py -->
```python
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_STATUS_CREATED, HTTP_STATUS_NOT_FOUND
from cerver.http import HttpError, HttpResult
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_handler, http_json
from cerver.http import http_cerver_set_method_not_allowed, http_cerver_set_not_found_route
from cerver.http import http_request_get_body_json, http_request_get_named_param_string

notes = {1: {"id": 1, "title": "first"}}

@http_json
def not_found (http_receive, request):
	raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

def register (http_cerver: int) -> None:
	http_cerver_set_not_found_route (http_cerver, http_handler (not_found))
	http_cerver_set_method_not_allowed (http_cerver, True)

	api = http_group (http_cerver, "api/notes")

	@api.get ("/")
	@http_json
	def notes_list (http_receive, request):
		return {"notes": list (notes.values ())}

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
		body = http_request_get_body_json (request) or {}

		note = {"id": len (notes) + 1, "title": body.get ("title")}
		notes[note["id"]] = note

		return HttpResult (note, HTTP_STATUS_CREATED, {"Location": f"/api/notes/{note['id']}"})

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

Start it. **The command does not return:** the process is the server, and it runs until it gets
`SIGINT` (Ctrl+C) or `SIGTERM`. It writes a lot to its terminal, a line for each connection and
each request, and that is normal.

<!-- guide: serve -->
```bash
python3 app.py
```

And from another terminal:

<!-- guide: run -->
```bash
curl -s http://localhost:8080/api/notes/1
```

<!-- guide: output -->
```json
{"id": 1, "title": "first"}
```

## What each piece does

- **`http_cerver_configuration ()`** creates a web cerver with the configuration that a service
  needs: event loops that read the requests, and a pool of threads that runs a handler in each one, so
  a client that waits does not take a thread. Nothing listens until
  `cerver_run ()`, which also stops the cerver with a signal, waits for the requests that are being
  answered and releases it.
- **`http_group ()`** creates a group of routes with a prefix. Its decorators (`get`, `post`, `put`,
  `patch`, `delete`) register a function for a method and a path.
- **`:id<int>`** is a typed param: `/api/notes/abc` does not match the route, so the handler never
  gets a value that is not a number. The types are `int`, `objectid`, and `*name` for the rest of
  the path.
- **`@http_json`** lets a handler return its data, and it goes **below** the decorator of the
  route. The data is answered as JSON with 200; an `HttpResult` has another status or headers;
  an `HttpError` can be raised from any depth; and any other exception is a 500 with a fixed
  body, with its traceback only in the log.

A handler is always a function `(http_receive, request)`. Without `@http_json` it sends its own
response, with functions like `http_response_json_send ()`.

## The answers that you did not write

A new note, with its status and its `Location`:

<!-- guide: run -->
```bash
curl -s -i http://localhost:8080/api/notes -d '{"title": "second"}' | tr -d '\r' | grep -i -E '^(HTTP|Location)'
```

<!-- guide: output -->
```text
HTTP/1.1 201 Created
Location: /api/notes/2
```

`-i` writes the status and the headers of the response before its body, and the rest of the line
keeps the two that matter here.

A path without a route, a param that is not a number, and a method that a path does not have:

<!-- guide: run -->
```bash
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/nothing
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/notes/abc
curl -s -i -X DELETE http://localhost:8080/api/notes/1 | tr -d '\r' | grep -i -E '^(HTTP|Allow)'
```

<!-- guide: output -->
```text
404
404
HTTP/1.1 405 Method Not Allowed
Allow: GET, HEAD, OPTIONS
```

The first two lines of `register ()` are why. **Without `http_cerver_set_not_found_route ()`, cerver
answers `200 {"msg": "HTTP Cerver!"}` to any path without a route,** and without
`http_cerver_set_method_not_allowed ()` a method that a path does not have is one more path
without a route. Set both in every service.

## Stop it

Go back to the terminal of the service and press Ctrl+C. It ends the requests that it was
answering and exits. **Do this before you start the service of the next chapter:** all of them use
the port 8080, and a second service in the same port ends at once, with
`Address already in use` among the lines of its log.

Next: [validate what a request sends](03-validate.md).
