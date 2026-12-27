# 3. Validate

<!-- guide-needs: curl jq -->

The service of the last chapter saves whatever it gets: a note without a title, a title of a
megabyte, a body that is a list. This chapter declares what a request can bring, and lets the
route check it.

## Schemas

A schema is a class with the fields of the data and their limits. A route that has one gets its
body, or its query, already validated and converted; **a request that does not match is answered
with 400 and every error at once,** before the handler runs.

Stop the service of the last chapter with Ctrl+C, and replace `app.py`:

<!-- guide: file app.py -->
```python
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_STATUS_CREATED, HTTP_STATUS_NOT_FOUND
from cerver.http import HttpError, HttpResult, HttpSchema, field
from cerver.http import http_body, http_json, http_openapi, http_query, http_response
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_handler
from cerver.http import http_cerver_set_max_body_size
from cerver.http import http_cerver_set_method_not_allowed, http_cerver_set_not_found_route

TITLE_MAXIMUM = 128
TAGS_MAXIMUM = 16
TAG_MAXIMUM = 32

# the biggest body of a request in bytes, a power of two
BODY_MAXIMUM = 1 << 16

class NoteInput (HttpSchema):
	"""What a client sends to create a note."""
	title: str = field (min_len=1, max_len=TITLE_MAXIMUM)
	tags: list [str] = field (default=list, max_items=TAGS_MAXIMUM, items=field (min_len=1, max_len=TAG_MAXIMUM))

class NotesQuery (HttpSchema):
	limit: int = field (default=20, minimum=1, maximum=100)
	tag: str | None = field (default=None, max_len=TAG_MAXIMUM)

class Note (NoteInput):
	"""A note of the service."""
	id: int

class Notes (HttpSchema):
	notes: list [Note]
	count: int

notes = []

@http_json
def not_found (http_receive, request):
	raise HttpError (HTTP_STATUS_NOT_FOUND, {"error": "Not found!"})

def register (http_cerver: int) -> None:
	http_cerver_set_not_found_route (http_cerver, http_handler (not_found))
	http_cerver_set_method_not_allowed (http_cerver, True)

	# for every route without its own limit, also the ones that do not expect a body
	http_cerver_set_max_body_size (http_cerver, BODY_MAXIMUM)

	api = http_group (http_cerver, "api/notes")

	@api.get ("/")
	@http_json
	@http_query (NotesQuery)
	@http_response (Notes)
	def notes_list (http_receive, request, query: NotesQuery):
		"""Returns the notes, only the ones with a tag when there is one."""
		selected = [note for note in notes if ((query.tag is None) or (query.tag in note.tags))]

		return Notes (notes=selected[:query.limit], count=len (selected))

	@api.post ("/", max_body_size=BODY_MAXIMUM)
	@http_json
	@http_body (NoteInput, strict=True)
	@http_response (Note, status=HTTP_STATUS_CREATED)
	def note_create (http_receive, request, body: NoteInput):
		"""Creates a note."""
		note = Note (id=len (notes) + 1, title=body.title, tags=body.tags)
		notes.append (note)

		return HttpResult (note, HTTP_STATUS_CREATED)

	http_openapi (http_cerver, "api/openapi.json", title="Notes", version="1.0")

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

A request with three problems gets the three:

<!-- guide: run -->
```bash
curl -s http://localhost:8080/api/notes -d '{"tags": 7, "color": "red"}'
```

<!-- guide: output -->
```json
{"errors": {"title": "Field title is required.", "tags": "Field tags is invalid.", "color": "..."}}
```

A good one is saved, and the query of the list is checked the same way:

<!-- guide: run -->
```bash
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/notes -d '{"title": "first", "tags": ["a"]}'
curl -s "http://localhost:8080/api/notes?tag=a&limit=5"
echo
curl -s -o /dev/null -w '%{http_code}\n' "http://localhost:8080/api/notes?limit=0"
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/notes -d '{"title": "second", "tags": [7]}'
```

<!-- guide: output -->
```text
201
{"notes": [{"title": "first", "tags": ["a"], "id": 1}], "count": 1}
400
400
```

## What to know about them

- **A field without a default is required.** Its type is its annotation: `str`, `int`, `float`,
  `bool`, a date, a `list` of them, a `Literal` with the values that it can have, another schema,
  or one of them with `None`. `field ()` has its limits.
- **The body is not converted, the query is.** A `"7"` is not an `int` in a JSON body; in a query
  everything arrives as text, so `limit=5` becomes a number and `tags=a,b` a list.
- **`strict=True` rejects the fields that the schema does not have.** Without it they are ignored,
  and a client that misspells `tilte` never learns it.
- **A list has its limits and the ones of its items.** `max_items` says how many items it has, and
  `items`, another `field ()`, the limits of each one. Without it a `list [str]` takes sixteen tags
  of a megabyte: give it to every list that a client sends. The error of an item has its place, like
  `tags.3`.
- **The decorators go below `@http_json`,** that answers their errors, and the handler gets `body`
  and `query` as arguments.
- **A handler can return a schema,** a list of them, or an `HttpResult` with one. A dict with
  schemas inside is not converted: return a schema that has them, like `Notes`. What a handler
  returns is not validated; `@http_response` is what the document of the service says.
- **The body may not be an object.** A list, a number or something that is not JSON is the error of
  the field `body`.

## The body has a size

`max_body_size` is a setting of a route, and `http_cerver_set_max_body_size ()` the one of every
route without its own. A bigger body is rejected by cerver with 413 before your handler runs, and
before it is read into memory. **Set the one of the cerver always:** its default is 512 MB, and a
`GET` can also bring a body.

<!-- guide: run -->
```bash
head -c 100000 /dev/zero | tr '\0' 'a' > big.txt
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/notes --data-binary @big.txt
```

<!-- guide: output -->
```text
413
```

## The document of the service

The same schemas describe the service. `http_openapi ()` adds a route with its OpenAPI document:
the routes, their params, what each one gets and what it answers.

<!-- guide: run -->
```bash
curl -s http://localhost:8080/api/openapi.json | jq -c '.paths | keys'
curl -s http://localhost:8080/api/openapi.json | jq -c '.paths["/api/notes"].post.responses | keys'
```

<!-- guide: output -->
```text
["/api/notes"]
["201","400"]
```

It shows every route of the service: add it only where that is wanted, or protect it. To give it the
authentication of a group, add it to that group with `HttpOpenApi`. The complete service adds it in
the same way to its public group, without a token, and only when its settings ask for it. A service
with the admin routes of [the chapter 7](07-measure.md) also needs it in a group: with
`http_openapi ()` they would be under the route of the document.

## Without a schema

The validators that the schemas use can be called one by one: `validate_body_string ()`,
`validate_query_int ()` and the rest get the values, the name of a field and a dict of errors, and
return the value or write its error. They are the way when the fields of a request depend on its
data. With them, **always check the errors:** the value of a field with an error is `None`.

The complete service declares its schemas in [`schemas.py`](../examples/service/schemas.py), and
gives them to each route in [`routes.py`](../examples/service/routes.py).

Next: [who sends the request](04-authenticate.md).
