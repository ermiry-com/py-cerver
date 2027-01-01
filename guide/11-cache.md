# 11. Cache

<!-- guide-needs: curl jq -->

A board that takes a second to compute, and that a whole organization opens at nine in the morning,
is computed once for each person. With a cache of responses it is computed once, and the others get
that answer without running the handler.

**That is also its risk: a kept answer does not run the handler, nor the permissions that it
checks.** What separates the answer of a person from the one of another is the scope of the route.
That is why every route with a cache has one: without it the service does not even declare the route.

## The service

Stop any service that is still running, and replace `app.py`. To keep the chapter short, the
organization comes in a header; in a real service it comes from the token of the request, as in
[`examples/responses/cached.py`](../examples/responses/cached.py):

<!-- guide: file app.py -->
```python
import sys
import time

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HttpCache
from cerver.http import http_cache_tag
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_json
from cerver.http import http_request_get_custom_header_string

boards = {"tacos": 1, "coffee": 1}

def organization_get (request) -> str | None:
	return http_request_get_custom_header_string (request, "X-Organization")

def board_scope (http_receive, request, key) -> bool:
	key.add (organization_get (request))
	return True

def register (http_cerver: int) -> None:
	cache = HttpCache (http_cerver, "boards", max_bytes=16 * 1024 * 1024, header=True)

	api = http_group (http_cerver, "api")

	@api.get ("/board", cache=cache.route (seconds=60, scope=board_scope))
	@http_json
	def board (http_receive, request):
		organization = organization_get (request)
		http_cache_tag (http_receive, f"board:{organization}")
		time.sleep (1)
		return {"organization": organization, "version": boards.get (organization)}

	@api.post ("/board")
	@http_json
	def board_update (http_receive, request):
		organization = organization_get (request)
		boards[organization] = boards.get (organization, 0) + 1
		cache.invalidate (f"board:{organization}")
		return {"version": boards[organization]}

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration ("app")
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
```

<!-- guide: serve -->
```bash
python3 app.py
```

Each organization gets its own board, and the second request of the first one does not run the
handler. With `header=True` the responses say where they came from:

<!-- guide: file board.sh -->
```bash
# the board of an organization, and if it was kept
curl -s -D headers.txt http://localhost:8080/api/board -H "X-Organization: $1" | jq -c .
grep -i '^x-cache' headers.txt | tr -d '\r' | tr 'A-Z' 'a-z'
```

<!-- guide: run -->
```bash
bash board.sh tacos
bash board.sh tacos
bash board.sh coffee
```

<!-- guide: output -->
```text
{"organization":"tacos","version":1}
x-cache: miss
{"organization":"tacos","version":1}
x-cache: hit
{"organization":"coffee","version":1}
x-cache: miss
```

What changes the board invalidates its answers, and only the ones with its tag:

<!-- guide: run -->
```bash
curl -s -o /dev/null -X POST http://localhost:8080/api/board -H 'X-Organization: tacos'
bash board.sh tacos
bash board.sh coffee
```

<!-- guide: output -->
```text
{"organization":"tacos","version":2}
x-cache: miss
{"organization":"coffee","version":1}
x-cache: hit
```

## What goes in the scope

**All that the handler looks at besides the url:** the organization, the role when it changes what
is seen, the user when the answer is personal, the language of a header. One that is left out gives
the answer of a person to another one.

- `key.add ()` takes a text or bytes. With `None` or an empty one the handler runs and nothing is
  kept, so an organization that did not come does not share an answer with anyone.
- **Every request adds the same parts, in the same order.** With `if (user): key.add (user)` and then
  `if (language): key.add (language)`, the user `es` and the language `es` are the same key, and one
  gets the answer of the other. Add it always and with its name, `key.add (f"user:{user or ''}")`,
  or return `False` when it did not come.
- Returning `False`, raising an exception and adding no part do the same: when in doubt, nothing
  is kept.
- `scope=HttpCache.PUBLIC` is for what is the same for everyone. A service with it in a route that
  has an authentication does not start, but cerver only knows its own: **a route that checks a key in
  a header of its own is not public.**
- `scope=HttpCache.CREDENTIALS` separates by `Authorization` and `Cookie`. It shares less, and there
  is nothing to write. A service with it in a route that authenticates by a certificate or by a
  function of its own does not start.
- The scope can not be async, and it must not wait: it runs in every request.
- **A kept answer does not run the handler, so what the handler checks is not checked.** A key or a
  certificate that the application blocks keeps its answers until their `seconds` end. Check it in the
  authentication of the route, or in the scope: with `False` the handler runs and answers.
- For clients with a certificate (mTLS), put its fingerprint in the key: `http_request_get_client_certificate ()`.
  `cerver_tls_reload ()` with an authority out rejects its new connections, but the ones already open
  still get answers, with the cache and without it. cerver does not read revocation lists.

## What to know

- **The query is a part of the key as it came:** `?a=1&b=2` and `?b=2&a=1` are two answers.
- **Only a `GET` with a 200 is kept,** and not a file, a stream, one with `Set-Cookie` or `Vary`, or
  one whose `Cache-Control` says `no-store`, `private` or `no-cache`. A `max-age` or an `Expires`
  shorter than the `seconds` of the route wins: with `max-age=0` nothing is kept.
- **Invalidate after the change was written.** Before it, a request can keep the old one again.
- **Each process has its own cache.** With two copies of the service, a change in one does not
  invalidate the answers of the other: they last their `seconds`, so choose how old one can be.
- **Requests that arrive together all run the handler:** a hundred equal ones before the first answer
  is ready are a hundred handlers.
- **It needs the event loops,** the default of `http_cerver_configuration ()`. With a thread for each
  connection every request runs its handler.
