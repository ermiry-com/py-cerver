# 7. Measure

<!-- guide-needs: curl jq -->

A service that runs has to tell how it is doing: what it answered, how long it took, and what
happened to one request among thousands. cerver counts most of it by itself. This chapter turns it
on, adds two numbers of your own, and reads them.

## A log that a program can read

By default the log is text for a person. In JSON each message is a line with its time, its level
and, when a request wrote it, the id and the trace of that request, so every line of one request
can be found together.

Stop any service that is still running, and replace `app.py`:

<!-- guide: file app.py -->
```python
import hmac
import os
import sys
import time

from cerver import cerver_init, cerver_end, cerver_run
from cerver.callbacks import callback_wrap
from cerver.http import HTTP_ROUTE_AUTH_TYPE_CUSTOM, HTTP_STATUS_CREATED
from cerver.http import HttpAuthenticationHandler, HttpResult
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_json
from cerver.http import http_cerver_admin_routes_set_authentication_handler
from cerver.http import http_cerver_enable_admin_routes, http_cerver_enable_admin_routes_authentication
from cerver.http import http_cerver_set_request_id, http_cerver_set_trace_context
from cerver.http import http_metric_add, http_metric_counter, http_metric_histogram, http_metric_observe
from cerver.http import http_request_get_custom_header_string
from cerver.utils import LOG_FORMAT_JSON, cerver_log_msg, cerver_log_set_format

# in seconds: the notes that take more than the last one are only in the total
NOTE_BUCKETS = [0.01, 0.1, 1]

# the key of who operates the service: without one the service does not start, an empty one would match anyone
METRICS_KEY = os.environ.get ("METRICS_KEY", "").encode ()
if (len (METRICS_KEY) < 32):
	sys.exit ("METRICS_KEY needs 32 characters or more")

# the results of an authentication handler
AUTHENTICATED = 0
REJECTED = 1

notes = []

def authenticate (http_receive, request) -> int:
	key = http_request_get_custom_header_string (request, "X-Metrics-Key")

	return AUTHENTICATED if (key and hmac.compare_digest (key.encode (), METRICS_KEY)) else REJECTED

# kept by the module: cerver calls it while the service runs
authentication = callback_wrap (authenticate, HttpAuthenticationHandler)

def register (http_cerver: int) -> None:
	# with both, each message of the log says the request that wrote it and the trace that a proxy started
	http_cerver_set_request_id (http_cerver, True)
	http_cerver_set_trace_context (http_cerver, True)

	# the metrics of the service are created before the cerver starts
	created = http_metric_counter (http_cerver, "notes_created_total", "The notes that were created")
	seconds = http_metric_histogram (http_cerver, "note_seconds", NOTE_BUCKETS, "How long a note takes to be created")

	api = http_group (http_cerver, "api")

	@api.post ("/notes")
	@http_json
	def note_create (http_receive, request):
		start = time.monotonic ()

		notes.append ({"id": len (notes) + 1})
		cerver_log_msg ("A note was created")

		http_metric_add (created, 1)
		http_metric_observe (seconds, time.monotonic () - start)

		return HttpResult (notes[-1], HTTP_STATUS_CREATED)

	# the metrics go in the admin routes of cerver, under the first group: /api/cerver/metrics.
	# They are for who operates the service: the second and the third line are not optional,
	# the first one alone gives them to anyone
	http_cerver_enable_admin_routes (http_cerver, True)
	http_cerver_enable_admin_routes_authentication (http_cerver, HTTP_ROUTE_AUTH_TYPE_CUSTOM)
	http_cerver_admin_routes_set_authentication_handler (http_cerver, authentication)

def main () -> int:
	# before the cerver exists, so its first messages are JSON too
	cerver_log_set_format (LOG_FORMAT_JSON)

	cerver_init ()

	service = http_cerver_configuration ("notes", port=8080)
	register (http_cerver_get (service))

	result = cerver_run (service)

	cerver_end ()

	return result

if (__name__ == "__main__"):
	sys.exit (main ())
```

Start it with a key for who reads its metrics, and with its log in a file, to read it from the
other terminal:

<!-- guide: run -->
```bash
umask 077
head -c 32 /dev/urandom | base64 | tr -d '\n' > metrics.key
printf 'X-Metrics-Key: %s' "$(cat metrics.key)" > metrics.header
```

The second file is the header that `curl` sends: written in a command, the key would be in the list
of the processes of the machine, for anyone in it to read.

<!-- guide: serve -->
```bash
METRICS_KEY=$(cat metrics.key) PYTHONUNBUFFERED=1 python3 app.py > service.log 2>&1
```

Without `PYTHONUNBUFFERED=1`, a log that goes to a file or to a pipe is written by blocks, and its last
lines are missing while the service runs. The image of the complete service has it too.

Create a note, with the header that a proxy that traces its requests sends:

<!-- guide: run -->
```bash
curl -s -o /dev/null http://localhost:8080/api/notes -X POST -H 'traceparent: 00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01'
sleep 1
grep 'A note was created' service.log | jq -c '{level, message, trace_id}'
grep '"method":"POST"' service.log | jq -c '{method, route, status, trace_id}'
```

<!-- guide: output -->
```text
{"level":"info","message":"A note was created","trace_id":"0af7651916cd43dd8448eb211c80319c"}
{"method":"POST","route":"/api/notes","status":201,"trace_id":"0af7651916cd43dd8448eb211c80319c"}
```

The first line is the one of the handler, and the second one is written by cerver for every
request: its client, its route, its status, its bytes and how long it took. Both have the same
`request_id` and `trace_id`. **A message that a handler writes with the functions of the log gets
them by itself;** one written with `print ()` does not, and it is not JSON either.

**Send the log to a file, to the terminal, or to another process.** A service must not read its own
`stdout` or `stderr` from a pipe with one of its threads: when the pipe is full, a message of cerver
can wait for that thread while the thread waits for Python, and the process stops.

## Metrics

The admin routes of cerver have, in `/api/cerver/metrics`, the numbers of the service in the text
format of Prometheus: the responses by status, the requests that were limited, rejected or left by
their client, and the threads that are busy. The ones that you created are with them:

<!-- guide: run -->
```bash
METRICS=http://localhost:8080/api/cerver/metrics
curl -s $METRICS -H @metrics.header | grep -E '^(notes_created_total|note_seconds_count|cerver_http_responses_total|cerver_thpool_threads) '
curl -s $METRICS -H @metrics.header | grep -E '^cerver_http_responses_total\{code="201"\}'
```

<!-- guide: output -->
```text
cerver_thpool_threads 4
notes_created_total 1
note_seconds_count 1
cerver_http_responses_total{code="201"} 1
```

Without the key, or with another one, there is nothing:

<!-- guide: run -->
```bash
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/cerver/metrics
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/api/cerver/metrics -H "X-Metrics-Key: another"
```

<!-- guide: output -->
```text
401
401
```

- **A counter only goes up:** how many notes, how many errors. What matters is how fast it grows.
- **A histogram counts in buckets** how long something took, or how big it was. Choose the buckets
  around the time that you expect: with all the notes in the first one, it tells nothing.
- There is also a gauge, a number that goes up and down, like the jobs that wait.

Three numbers of cerver are worth an alert before any of your own:

| Metric | What it tells |
|---|---|
| `cerver_http_responses_total{code="500"}` | The handlers that failed |
| `cerver_thpool_threads_working` next to `cerver_thpool_threads` | Every thread busy: the next request waits, 32 seconds by default, and then gets a 503 |
| `cerver_http_limiter_limited_total{limiter="accounts"}` | The requests that the limiter `accounts` answered with 429 |

**When every route is slow and the threads are free, look for a thread of your own that calculates
without a pause.** Python runs one thread at a time and by default gives each turn up to 5
milliseconds, so a request waits for several of them: a service that answered thousands a second can
answer a hundred. Give that work to another process.

## Who can read them

**The metrics and the log are for who operates the service, not for its clients.** They tell its
routes, its load and its errors. The same key opens the other admin routes, with the versions and
the stats of each route (`/api/cerver/info` and `/api/cerver/stats`), and **cerver turns all of
them on without an authentication when it is not asked for one:** never call
`http_cerver_enable_admin_routes ()` without the two lines that follow it.

**They go under the first group of the service,** `/api/cerver` here: the complete service adds
every route to a group, the one of its API first, in [`routes.py`](../examples/service/routes.py).
 The complete service turns them on only with the setting `METRICS_KEY`, that its
[compose](../examples/service/deployment/docker-compose.yml) gives it from a secret, like the one
of the tokens; and [its proxy](../examples/service/deployment/nginx/default.conf) answers 404 to
any path with a `cerver` part, so they are only reached from inside its network, with the key. Its log is JSON with the setting `LOG_JSON`.

Next: [what changes if you come from FastAPI or Flask](08-from-fastapi-flask.md).
