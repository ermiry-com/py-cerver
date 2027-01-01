![Cerver Banner](https://ermiry.com/api/images/cerver/banner.png)

PyCerver is a pure Python wrapper around the [cerver](https://cerver.ermiry.com) framework. It uses the built-in ctypes module to interface with cerver, and provides Python helpers for the common cerver functionality: HTTP services with groups and decorators, request values as Python text, JSON responses, validators, JWTs, thread pools, job queues, workers, TCP / UDP cervers and clients with the objects of the protocol encoded as CBOR, and game cervers with their lobbies. You can check the original project's source code [here](https://github.com/ermiry/cerver)!

## Compatibility

| pycerver | cerver | Python |
|---|---|---|
| 1.5b-1 | 2.4 or newer of the 2.x line, built with `CURL=1` | 3.10 to 3.14 |
| 1.4b-1 | 2.3 or newer of the 2.x line, built with `CURL=1` | 3.10 to 3.14 |
| 1.3b-1 | 2.2 or newer of the 2.x line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2.4 | 2.1.1 or newer of the 2.x line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2.3 | 2.1.1 or newer of the 2.x line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2.2 | 2.1.1 or newer of the 2.x line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2.1 | 2.1 or newer of the 2.x line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2 | 2.1 or newer of the 2.x line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-37 | 2.1b-41 or newer of the 2.1 line, also cerver 2.1, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-36 | 2.1b-41 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-35 | 2.1b-41 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-34 | 2.1b-41 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-33 | 2.1b-41 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-32 | 2.1b-41 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-31 | 2.1b-40 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-30 | 2.1b-40 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-29 | 2.1b-40 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-28 | 2.1b-40 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-27 | 2.1b-38 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-26 | 2.1b-38 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-25 | 2.1b-38 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-24 | 2.1b-38 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-23 | 2.1b-37 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-22 | 2.1b-35 to 2.1b-36 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-21 | 2.1b-34 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-20 | 2.1b-33 to 2.1b-34 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-19 | 2.1b-32 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-18 | 2.1b-31 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-17 | 2.1b-30 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-16 | 2.1b-29 to 2.1b-30 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-15 | 2.1b-28 to 2.1b-30 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-14 | 2.1b-27 to 2.1b-30 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-13 | 2.1b-26 to 2.1b-30 of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-12 | 2.1b-25 or newer of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-11 | 2.1b-24 or newer of the nightly line, built with `CURL=1` | 3.10 to 3.14 |
| 1.2b-10 | 2.1b-23 or newer of the nightly line | 3.10 to 3.14 |
| 1.2b-9 | 2.1b-22 or newer of the nightly line | 3.10 to 3.14 |
| 1.2b-8 | 2.1b-21 of the nightly line | 3.10 to 3.14 |
| 1.2b-7 | 2.1b-20 of the nightly line | 3.10 to 3.14 |
| 1.2b-6 | 2.1b-19 to 2.1b-20 of the nightly line | 3.10 to 3.14 |
| 1.2b-5 | 2.1b-18 to 2.1b-20 of the nightly line | 3.10 to 3.14 |
| 1.2b-4 | 2.1b-17 of the nightly line | 3.10 to 3.14 |
| 1.2b-3 | 2.1b-16 of the nightly line | 3.10 to 3.14 |
| 1.2b-2 | 2.1b-15 of the nightly line | 3.10 to 3.14 |
| 1.2b-1 | 2.1b-13 of the nightly line | 3.10 to 3.14 |
| 1.1.31 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.30 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.29 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.28 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.27 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.26 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.25 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.24 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.23 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.22 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.21 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.20 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.19 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.18 | 2.0.4 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.17 | 2.0.2 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.16 | 2.0.2 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.15 | 2.0.2 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.14 | 2.0.2 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.13 | 2.0.2 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.12 | 2.0b-89 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.11 | 2.0b-89 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.10 | 2.0b-84 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.9 | 2.0b-83 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.8 | 2.0b-82 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.7 | 2.0b-81 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.6 | 2.0b-80 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.5 | 2.0b-77 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.4 | 2.0b-76 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.3 | 2.0b-75 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.2 | 2.0b-74 or newer, before 2.1 | 3.10 to 3.14 |
| 1.1.1 | 2.0b-73 or newer, before 2.0b-74 | 3.10 to 3.14 |
| 1.1 | 2.0b-72 or newer, before 2.0b-74 | 3.10 to 3.14 |
| 1.0 | 2.0b-64 or newer, before 2.0b-74 | 3.10 to 3.14 |

PyCerver loads `libcerver.so` at import time: from the path in the `CERVER_LIBRARY` environment variable, then from `/usr/local/lib/libcerver.so`, then by its name, as the system linker finds it (the copy that the process already loaded, `LD_LIBRARY_PATH` and the paths of the system), and at last the one that a compiled package brings. With a cerver older than the one of the table, `import cerver` raises `CerverLibraryError`, an `ImportError` that says which one is needed (since 1.2b-23). The breaking changes of each version are in [incompatibilities.md](incompatibilities.md).

## Installation

1. Compile and install cerver (see [cerver-install.sh](cerver-install.sh))

``` bash
bash cerver-install.sh
```

2. Install pycerver, from the tag of its version

``` bash
pip install https://github.com/ermiry-com/py-cerver/archive/refs/tags/1.5b-1.tar.gz
```

[PyPI](https://pypi.org/project/pycerver/) does not have every version: check in the table above that the cerver you have works with the one that `pip install pycerver` gives you.

### Compiled packages

The releases have compiled packages for Linux `x86_64` and `aarch64` (glibc 2.34 or newer) with their `libcerver.so` inside, so cerver does not need to be compiled. The name of the file has the version without its dash:

``` bash
pip install pycerver-1.5b1-py3-none-manylinux_2_34_x86_64.whl
```

- The cerver inside is the one in `cerver/bundled/version.txt`, with its `NOTICE` and its licenses next to it
- OpenSSL is not inside: the package uses the OpenSSL 3 of the system (`libssl3` in Debian and Ubuntu; `openssl-libs` in Fedora, or `openssl3-libs` where the system has a newer OpenSSL, like Fedora 45), so its security fixes come from there. Alpine and the systems without OpenSSL 3 need cerver compiled as before
- A `libcerver.so` in `CERVER_LIBRARY`, in `/usr/local/lib` or where the system linker finds it is used first. The one of the package does not take the place of a `CERVER_LIBRARY` or of a file in `/usr/local/lib` that can not be loaded: that is an error. If it is older than the table above, `import cerver` raises `CerverLibraryError` with its path and how to use the one of the package: it is never skipped in silence
- A library that is linked with `-l cerver` uses the copy that pycerver loaded when `cerver` is imported before it; loaded first, it needs a cerver in the system, and pycerver uses that same copy when `CERVER_LIBRARY` and `/usr/local/lib` do not have another one
- Its cerver is built without `CURL=1`: `http_auth_request ()` always returns 1, the remote authentication needs a cerver that is compiled with it. It is also built without `ZLIB=1`, so its responses are not compressed with gzip, nor the messages of its WebSockets
- The license of the compiled package is the one of pycerver (MIT) with the ones of cerver (Apache 2.0) and of the code that it includes, in `cerver/bundled/`, with their notices in `thirdparty.txt`

You can also use the source distribution without installing it, with your `PYTHONPATH` pointing to it:

``` bash
export PYTHONPATH=/path/to/py-cerver:$PYTHONPATH
```

## Getting Started

A web service with a group of two endpoints, that runs until it gets SIGINT or SIGTERM:

``` python
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver import CERVER_HANDLER_TYPE_EVENTS
from cerver.http import HTTP_STATUS_OK, REQUEST_METHOD_GET
from cerver.http import http_cerver_configuration, http_cerver_get, http_group
from cerver.http import http_request_get_named_param_string, http_response_json_send

def hello (http_receive, request):
	"""GET /api/hello"""
	http_response_json_send (http_receive, HTTP_STATUS_OK, {"msg": "Hello from pycerver!"})

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration ("quick", port=8080, handler_type=CERVER_HANDLER_TYPE_EVENTS)
	http_cerver = http_cerver_get (service)

	api = http_group (http_cerver, "api/hello", REQUEST_METHOD_GET, hello)

	@api.get ("/:name")
	def hello_name (http_receive, request):
		"""GET /api/hello/:name"""
		name = http_request_get_named_param_string (request, "name")
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"msg": f"Hello {name}!"})

	# starts the cerver in its own thread, and stops it and tears it down with SIGINT or SIGTERM
	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
```

``` bash
curl http://localhost:8080/api/hello/world
```

## Packages

| Package | What it has |
|---|---|
| `cerver` | The cerver: creation, configuration, `cerver_run`, handlers, events, errors, files, timer, packets and connections |
| `cerver.http` | The HTTP cerver: routes, groups and decorators, middleware, requests, responses, handlers that return their data (`http_json`), schemas of the body and the query with their OpenAPI document, signed links and requests, calls to other services with a total time, requests that never run twice, async handlers with one loop of asyncio, the time of a request and the limits of a service with too many, the cache of the responses, live events, works after the response, downloads by parts, validation, JWTs, origins, proxies, compression, metrics, WebSocket (endpoints, rooms, broadcast and the client), the client of HTTP requests and the parts of an absolute url, and HTTP/2 (its settings and stats, frames, streams, HPACK and its Huffman code) |
| `cerver.threads` | Threads, the thread pool and its stats, job queues with priorities, workers, their health and the worker manager |
| `cerver.settings` | `Settings`, the variables of a service checked when it starts, with secrets that are never printed |
| `cerver.http.mcp` | `HttpMcp`, an MCP server in the routes of a service: tools that a model calls, with who calls in each request. It does not start without an authentication, and whoever that one lets in can call every tool |
| `cerver.network` | Address resolution and parsing, sockets and UDP |
| `cerver.client` | The cerver client: connections, events, errors and files |
| `cerver.testing` | `HttpTestClient`, that tests the routes of an application against its real cerver |
| `cerver.types`, `cerver.utils` | The `String` of cerver and the log |

Every package has an explicit `__all__`, and the raw bindings keep the names of the C functions. A callback that is passed to a raw binding has to be a `CFUNCTYPE` object (like `HttpHandler (function)`); the helpers (`http_group`, `HttpGroup`, `http_handler`, `cerver_event_on`, `Worker`, ...) take plain Python functions and keep them alive.

## Guide

The [guide](guide/README.md) goes in the order that a service is built: install, the first route, validate, authenticate, test and deploy, what changes from FastAPI and Flask, and [how to update a service of pycerver 1.1](guide/09-from-pycerver-1.1.md). Every block of its code is run by the workflows of the repository: the ones that install a release, when a pre-release is published, and the rest in every pull request.

## Examples

The [examples](examples) run with `python3 examples/<folder>/<example>.py`, and read the port from `PORT`:

| Folder | What they show |
|---|---|
| `basics` | The smallest service, its configuration from the environment (address, threads, limits, timeouts and policies), settings that are checked when it starts, static files, the version, and the metrics, the trace & the log in JSON of a service |
| `routing` | Groups, subgroups, typed and catch all params, the answers without a route and the routes tree |
| `requests` | Query, JSON body, headers, typed validators, schemas with their OpenAPI document, calls to other services, the real IP behind proxies with request ids, the methods of the parser (QUERY, WebDAV) with its lenient flags, the bodies that are read by pieces, and the clients that leave with the timeouts in milliseconds |
| `responses` | JSON and prebuilt error responses, custom headers, files, streams, redirects, entity tags and gzip, handlers that return their data, and downloads of CSVs and ZIPs |
| `auth` | JWTs, a custom authentication, signed links and requests, and the admin routes with their metrics |
| `uploads` | Multipart uploads, a validated image and the files deleted when the request ends |
| `middleware` | The middleware of the cerver, of a group and of an endpoint, and CORS |
| `service` | A complete service: users, organizations with roles and their notes in MongoDB, with checked settings, schemas, a limiter, a health listener, requests that never run twice and metrics, its tests, its image, and two copies behind nginx |
| `workers` | A job queue that handles requests in its own thread, the worker manager, and a worker without HTTP with its health check |
| `protection` | Limits for each client and for the requests at once, a health listener in its own port, and requests that never run twice |
| `testing` | The tests of the routes of a service |
| `agents` | An MCP server with two tools and its authentication |
| `websockets` | A WebSocket echo with permessage-deflate, a subprotocol and pings, a chat with rooms and broadcast, and the WebSocket client of cerver with reconnection |
| `client` | A TCP and UDP client of a cerver, with reconnection |
| `coroutines` | Async handlers that wait without a thread, a slow API called by a hundred requests at once, and live events with the works that run after a response |

**The order of a signature and an `Idempotency-Key`:** `@http_signed_request` and `@http_signed_url` go above the
`HttpJson` with `once=`, so the signature is checked first. Below it, the `HttpJson` raises a `TypeError` when the
handler is created; a decorator between them needs `functools.wraps`, that keeps the mark of the signature.

**An `HttpAuthenticationHandler` returns 0 to accept a request, or what `http_auth_request ()` returned.** Created with
`callback_wrap ()`, any other result rejects it, also `True` and `False`, and so does a function that fails. A `before`
middleware rejects with `HTTP_MIDDLEWARE_RESULT_STOP`: one that returns `False` lets the request continue.

**An `HttpDecodeData` that fails gives no data to a request whose token is good:** its handler takes a request without
its data as one that is rejected, never as one without limits.

## TypeScript and zod

The OpenAPI document of a service (`http_openapi`) is enough to generate the types and the zod schemas of its clients, pycerver does not have a generator of its own. With [`@hey-api/openapi-ts`](https://heyapi.dev) and zod 4:

``` javascript
import { createClient } from "@hey-api/openapi-ts";

await createClient ({ input: "openapi.json", output: "src/api", plugins: ["@hey-api/typescript", "zod"] });
```

It writes a schema for each `HttpSchema` (`zItem`) and one for the query, the body and the response of each route, and the same document gives the same files: a CI that generates them again finds a change of the contract.

## Tests

The tests run in Docker, against a cerver compiled from its sources (see [tests/README.md](tests/README.md)):

``` bash
CERVER_DIR=/path/to/cerver ./tests/build.sh
./tests/run.sh
```

You can also take a look at the official [wiki](https://github.com/ermiry-com/py-cerver/wiki) to get better explanations about all the methods that are available in the framework.

---

Ermiry - Never Stop Creating
