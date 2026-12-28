![Cerver Banner](https://ermiry.com/api/images/cerver/banner.png)

PyCerver makes web services in Python over [cerver](https://cerver.ermiry.com). Cerver receives the requests in its event loops, in C, and the threads of Python take the ones that are ready: with their route found and their body complete.

This is the branch of pycerver 2.0, for cerver 3.0. It is a new API: the services of pycerver 1.x are changed with the [table of equivalences](migration.md).

## Compatibility

| pycerver | cerver | Python |
|---|---|---|
| 2.0b-1 | 3.0b-34 or newer, of the 3.x line | 3.10 to 3.14 |

PyCerver loads `libcerver.so` when it is imported: from the path in the `CERVER_LIBRARY` environment variable, then from `/usr/local/lib/libcerver.so`, and then from the paths of the system linker. With an older cerver the import raises `CerverLibraryError`, that tells which one it needs.

## Installation

The package has an extension in C, that is compiled with the headers of cerver and is not linked with it:

``` bash
CERVER_INCLUDE=/usr/local/include pip install .
```

## Getting Started

``` python
from cerver.http import HttpApp
from cerver.http import HttpContext

app = HttpApp (port=8080, threads=8)
items = app.group ("/api/items")

@items.get ("/:id<objectid>")
def item_get (context: HttpContext):
	return {"id": context.params["id"]}

app.run ()
```

`run ()` returns after a SIGINT, a SIGTERM or `app.shutdown ()`, when the requests that were received are answered, or some seconds after `drain_timeout`: it raises `HttpAppError` if one did not end. The process needs that time: `docker stop` waits 10 seconds without its `--time`, and `drain_timeout` is 32. [examples/items.py](examples/items.py) is a complete API, with authentication and errors.

## Requests

| | |
|---|---|
| `context.params`, `context.query`, `context.form` | The values of the route, of the query and of a form, by name |
| `context.header (name)` | A header, or None |
| `context.client_ip` | The address of the client; behind a proxy, only with it in the `trusted_proxies` of the application, and it has to write `X-Forwarded-For` |
| `context.json ()` | The value of a JSON body, it raises `ValueError` when it is not valid |
| `context.body` | The body without a copy, a read only `memoryview` of the memory of cerver |
| `context.body_copy ()` | The body in `bytes` |
| `context.user`, `context.state` | What the authentication returned, and what the middlewares leave for the handler |

**The context is only valid until its handler returns:** after that everything of its request raises `HttpContextError`. A view of the body keeps its bytes for as long as it is used, also the slices and the arrays of NumPy, but its request does not end until then, and its connection waits. A view that is kept is logged after some seconds, and the connection is cut after `request_timeout`; what a handler needs later is taken with `body_copy ()`.

## Responses

A handler returns a text, bytes, or a value that is sent in JSON, with the status of `context.status`. It can also call `send_text ()`, `send_json ()`, `send_bytes ()` or `send_file ()`, once. `raise HttpError (404, "Not found!")` ends the request from any depth. An error that a handler does not take is logged and answered with 500, and one that answers nothing too.

The type of a text is `text/plain`, the one of a value `application/json` and the one of bytes `application/octet-stream`, without a `set_header ("Content-Type", …)`; a file has the one of its extension.

**The path of `send_file ()` is not checked.** A param is decoded, so it can have `../` with its slashes: the name of a file that comes from the client is searched in what the application knows, or its resolved path is compared with the one of its directory.

A response with the status 204 or 304 is sent without its body. The bodies are JSON of the standard, in UTF-8: `NaN` and `Infinity` are an error in both directions, a number that a float can not have is read as an infinite, and a text that UTF-8 can not have is sent as an escape in JSON and as `?` in a text.

## Authentication and middlewares

``` python
def authenticate (context: HttpContext):
	return users.get (context.header ("Authorization"))

private = app.group ("/api/private", auth=authenticate)

@private.before
def log_request (context: HttpContext):
	print (context.user, context.path)
```

The authentication returns the user, or None or False to answer with 401. The methods of an application are not coroutines or generators: an `async def` is refused when it is added. The middlewares run after it, the ones of the outer groups first; one that returns a value answers the request. They run in the thread of the handler, **when the body of the request was already received:** `max_body_size` is what limits a client without permission, that is 512 MB without it.

## Threads

Each thread handles one request at a time. The ones that wait have a place in a queue (`queue_size`) for some time (`queue_timeout`), the other ones are answered with 503. The client of a handler that lasts more than `request_timeout`, 300 seconds without it, gets a 503 too, and the handler is not interrupted. The handlers share the GIL: more threads help the ones that wait for a database or for another service, and make the ones that only calculate slower.

A response of more than 1 MB keeps its thread until the client reads it, or until `send_timeout`: some clients that do not read can take all of them. The files and the large responses for the public go behind a proxy that receives them, or with a short `send_timeout`.

The event loops of cerver need a processor when a request arrives. With more threads and loops than processors, the slowest requests wait for one: `loops` sets how many there are, one for each processor without it.

With more than one loop, another process of the same user can listen in the same port without an error, and they share its connections.

## Tests

They run in Docker, with cerver compiled from its sources:

``` bash
CERVER_DIR=/path/to/cerver ./tests/build.sh
./tests/run.sh

SANITIZER=address,undefined CERVER_DIR=/path/to/cerver ./tests/build.sh
./tests/run.sh asan
```

---

Ermiry - Never Stop Creating
