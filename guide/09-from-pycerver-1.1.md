# 9. From pycerver 1.1

<!-- guide-needs: curl -->

A service that runs with pycerver 1.1 needs four things to run with the 1.2: cerver 2.1.1, eleven names
that changed, a look at the clients that read until the connection closes, and a look at three
settings. This chapter does them with a small service of the 1.1.

First update to the last 1.1, and check that your service works with it: most of what changed since
the first ones is already there, and this chapter starts from it.

## cerver and pycerver together

pycerver 1.2 needs cerver 2.1.1, and pycerver 1.1 needs cerver 2.0: **one does not load with the cerver
of the other,** and since pycerver 1.1.28 the error of `import cerver` says which one it needs. With the
compiled package of [chapter 1](01-install.md) there is nothing else to do, because it has its cerver
inside. If your image compiles cerver, change its version and the one of pycerver in the same commit:
**updating only cerver stops every service that still has the 1.1.**

A `libcerver.so` of the 2.0 that stays in `/usr/local/lib` is used before the one of the package: remove
it, or install the 2.1.1 there.

## The names

| In the 1.1 | In the 1.2 |
|---|---|
| `RequestMethod` | `HttpRequestMethod` |
| `http_abort_reason_string ()` | `http_abort_reason_to_string ()` |
| `http_client_state_string ()` | `http_client_state_to_string ()` |
| `http_header_string ()` | `http_header_to_string ()` |
| `http_method_str ()` | `http_request_method_to_string ()` |
| `http_range_type_string ()` | `http_range_type_to_string ()` |
| `http_receive_status_str ()` | `http_receive_status_to_string ()` |
| `http_request_method_str ()` | `http_request_method_to_string ()` |
| `http_stage_string ()` | `http_stage_to_string ()` |
| `http_status_string ()` | `http_status_to_string ()` |
| `http_trusted_proxies_string ()` | `http_trusted_proxies_to_string ()` |

They take the same and return the same names, but for a value that does not exist: now all of them say
`Undefined`, and some of the old ones said the first name of their list. The old names do not exist anymore, so a module that imports
one fails when it starts, and not later.

This is a service of the 1.1, with two of them:

<!-- guide: file service/app.py -->
```python
import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_json
from cerver.http import http_request_get_method, http_request_method_str, http_status_string

def register (http_cerver: int) -> None:
	api = http_group (http_cerver, "api")

	@api.get ("/method")
	@http_json
	def method (http_receive, request):
		name = http_request_method_str (http_request_get_method (request))

		return {"method": name.decode (), "ok": http_status_string (200).decode ()}

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration ("old", port=8080)
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if (__name__ == "__main__"):
	sys.exit (main ())
```

And this changes the names in the files of a folder, and writes each line that it changed. Run it in a
folder that is in git, to read what it did before you keep it:

<!-- guide: file rename.py -->
```python
import re
import sys
from pathlib import Path

NAMES = {
	"RequestMethod": "HttpRequestMethod",
	"http_abort_reason_string": "http_abort_reason_to_string",
	"http_client_state_string": "http_client_state_to_string",
	"http_header_string": "http_header_to_string",
	"http_method_str": "http_request_method_to_string",
	"http_range_type_string": "http_range_type_to_string",
	"http_receive_status_str": "http_receive_status_to_string",
	"http_request_method_str": "http_request_method_to_string",
	"http_stage_string": "http_stage_to_string",
	"http_status_string": "http_status_to_string",
	"http_trusted_proxies_string": "http_trusted_proxies_to_string"
}

OLD_NAME = re.compile (rf"\b({'|'.join (NAMES)})\b")

def main (folder: str) -> None:
	for path in sorted (Path (folder).rglob ("*.py")):
		with open (path, encoding="utf-8", newline="") as source:
			text = source.read ()

		for number, line in enumerate (text.splitlines (), 1):
			for name in OLD_NAME.findall (line):
				print (f"{path}:{number} {name} -> {NAMES[name]}")

		if (OLD_NAME.search (text)):
			with open (path, "w", encoding="utf-8", newline="") as source:
				source.write (OLD_NAME.sub (lambda found: NAMES[found.group ()], text))

if (__name__ == "__main__"):
	main (sys.argv[1])
```

<!-- guide: run -->
```bash
python3 rename.py service
```

<!-- guide: output -->
```text
service/app.py:5 http_request_method_str -> http_request_method_to_string
service/app.py:5 http_status_string -> http_status_to_string
service/app.py:13 http_request_method_str -> http_request_method_to_string
service/app.py:15 http_status_string -> http_status_to_string
```

It only looks in the files that end in `.py`, and a name that your code builds by pieces is yours to
find.

## The connections stay open

**This is the change that breaks clients.** In the 1.1, a cerver closed each connection after its
response. In the 1.2, `http_cerver_configuration ()` creates a cerver with event loops, that keeps the
connection for the next request, up to 128 seconds without one.

Start the service:

<!-- guide: serve -->
```bash
python3 service/app.py
```

Two requests of the same `curl` now use one connection. The number is how many it had to open for each:

<!-- guide: run -->
```bash
URL=http://localhost:8080/api/method
curl -s -w ' %{num_connects}\n' $URL $URL
```

<!-- guide: output -->
```text
{"method": "GET", "ok": "OK"} 1
{"method": "GET", "ok": "OK"} 0
```

Browsers, `curl`, `requests` and nginx know when a response ends by its `Content-Length`, and need no
change. **A client that you wrote over a socket, and that reads until the cerver closes, waits those 128
seconds.** It has two ways out: to read the `Content-Length`, or to ask for the close as this one does:

<!-- guide: file client.py -->
```python
import socket

REQUEST = b"GET /api/method HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"

with socket.create_connection (("localhost", 8080), timeout=5) as connection:
	connection.sendall (REQUEST)

	response = b""
	while (piece := connection.recv (4096)):
		response += piece

print (response.split (b"\r\n\r\n")[1].decode ())
```

<!-- guide: run -->
```bash
python3 client.py
```

<!-- guide: output -->
```text
{"method": "GET", "ok": "OK"}
```

When you can not change the clients, the service closes the connections like before with
`http_cerver_set_keep_alive (http_cerver, False)`, before `cerver_run ()`.

## What to check in your service

- **`n_threads` are now handlers, and not connections.** In the 1.1 a client that connected and sent
  nothing took a thread, so services had many. In the 1.2 a thread is only taken while a handler runs, or
  a custom authentication, so clients that wait do not stop the others. `n_threads=0` does not start: the
  event loops need the threads.
- **A size of 0 is not "without a limit" anymore.** `http_cerver_set_max_url_size ()` and
  `http_cerver_set_max_header_size ()` with 0 set the default, 8 KB and 64 KB. A service that takes longer
  ones gives their number.
- **What decodes a token or names an upload must not wait.** The functions of
  `http_group_set_decode_data ()`, `http_cerver_set_uploads_filename_generator ()` and
  `http_cerver_set_uploads_dirname_generator ()` can run in the thread that reads the other connections: no
  database and no other service there. The handlers, the middlewares and a custom authentication still run
  in the pool, and can wait.
- **A request that waits too long for a thread is a 503.** With every thread busy and the queue full, a
  request waits 32 seconds for its place. Before, the cerver stopped accepting connections and its client
  waited without an answer. `cerver_set_overload_wait_timeout ()` changes the time.
- **The methods have other numbers.** `REQUEST_METHOD_UNDEFINED` is 255, and it was 34. It only matters if
  you stored the number instead of the name.
- **The settings of `http_endpoint_configure ()` go by their name.** There are four new ones before `before`,
  `after` and `limiter`, so a call that gives those by their position changes. The decorators do not.
- **A request with a version of HTTP that is not a 1.x is an error.** A first line with `HTTP/3.0` was served
  like the others. No real client sends it.

## If you need more time

The model of the 1.1 is still there, a thread for each connection, that is closed after its response:
give its `handler_type` to `http_cerver_configuration ()`. This is the same service with it:

<!-- guide: file threads.py -->
```python
import sys

from cerver import CERVER_HANDLER_TYPE_THREADS
from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import http_cerver_configuration, http_cerver_get

from service.app import register

cerver_init ()

service = http_cerver_configuration ("old", port=8080, handler_type=CERVER_HANDLER_TYPE_THREADS)
register (http_cerver_get (service))

result = cerver_run (service)

cerver_end ()

sys.exit (result)
```

<!-- guide: serve -->
```bash
python3 threads.py
```

<!-- guide: run -->
```bash
URL=http://localhost:8080/api/method
curl -s -w ' %{num_connects}\n' $URL $URL
```

<!-- guide: output -->
```text
{"method": "GET", "ok": "OK"} 1
{"method": "GET", "ok": "OK"} 1
```

It is deprecated, and it writes a warning each time that the service starts. It lets you update now and
move to the event loops another day.

## What does not change

Your routes, groups, decorators, schemas, middlewares, `HttpError` and `HttpResult`, the tests with
`HttpTestClient`, the workers and the settings are the same, and so are the statuses and the bodies of the
responses. The [incompatibilities](../incompatibilities.md) have this list in short, and under it the
changes of each beta.
