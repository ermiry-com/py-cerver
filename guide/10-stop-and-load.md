# 10. Stop and load

<!-- guide-needs: curl jq -->

Two moments when a service answers late or not at all: when it stops, and when it has more
requests than it can handle. In both, a 503 at once is better than a connection that fails or
an answer that nobody waits for anymore. This chapter turns on the settings for them. They are
off by default.

## The service

Stop any service that is still running, and replace `app.py`:

<!-- guide: file app.py -->
```python
import asyncio
import sys
import time

from cerver import cerver_init, cerver_end, cerver_run, cerver_set_stop_delay
from cerver.http import http_cerver_configuration, http_cerver_get, http_group, http_json
from cerver.http import http_cerver_set_queue_timeout, http_cerver_set_ready_route
from cerver.http import http_in_time, http_receive_time_left

def register (http_cerver: int) -> None:
	api = http_group (http_cerver, "api")

	@api.get ("/slow", timeout=2000)
	@http_json
	def slow (http_receive, request):
		time.sleep (1)
		return {"left": http_receive_time_left (http_receive)}

	@api.get ("/late", timeout=300)
	@http_json
	async def late (http_receive, request):
		await http_in_time (http_receive, asyncio.sleep (10))
		return {"never": True}

def main () -> int:
	cerver_init ()

	service = http_cerver_configuration ("app", n_threads=1)
	cerver_set_stop_delay (service, 2000)

	http_cerver = http_cerver_get (service)
	http_cerver_set_ready_route (http_cerver, b"/ready")
	http_cerver_set_queue_timeout (http_cerver, 500)

	register (http_cerver)

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
```

<!-- guide: serve -->
```bash
python3 app.py &
echo $! > app.pid
wait
```

## The time of a request

`timeout` is a setting of a route, in milliseconds: from the last byte of the request until its
response starts, with what it waited for a thread. `group.timeout ()` sets the one of every route
of a group.

**A handler that runs is never interrupted.** The time does two things: a request that is still
waiting for a thread when it ends gets a 503 and its handler does not run, and a handler can ask
how much it has left, in seconds, to give only that time to a query or to another service:

<!-- guide: run -->
```bash
curl -s http://localhost:8080/api/slow | jq '.left > 0 and .left <= 1'
```

<!-- guide: output -->
```text
true
```

`http_receive_time_left ()` returns `None` in a route without a time, which is also what
`ServiceClient` takes as "the time of the client".

An async handler can be stopped where it awaits. `http_in_time ()` awaits something with the time
that is left, cancels it when it ends, and the request is answered with a 503:

<!-- guide: run -->
```bash
curl -s -w "%{http_code}\n" http://localhost:8080/api/late
```

<!-- guide: output -->
```text
{"error": "Service unavailable!"}503
```

A handler that is not async can not be stopped, but its client does not have to wait for it: with
`timeout_answer=True` next to the `timeout`, or `group.timeout (300, answer=True)`, cerver answers the
503 when the time ends. The handler goes on until it returns and keeps its thread, so this does not
make room for more requests. What it sends later is discarded. It needs event loops, a handler can not
open live events in a route with it, and it is for the routes that can take long, because it costs a
little in each request.

**The `after` of `http_json` still gets the result of that handler,** a 200 that its client never saw.
A handler that has to know it looks at `http_receive_time_left ()` before it returns: 0 is late. An
`after` only has its `seconds`, that start with the handler and not with the request, so to compare
them with the time of the route is an approximation.

## More requests than threads

This service has one thread and each request takes a second. Without a limit, the tenth one that
arrives waits nine seconds, and its client probably left. With
`http_cerver_set_queue_timeout (http_cerver, 500)` a request that waited more than half a second
is answered with 503 and a `Retry-After`, and its handler does not run:

<!-- guide: run -->
```bash
for i in 1 2 3 4; do
	curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/api/slow &
done | sort | uniq -c | awk '{ print $2 }'
```

<!-- guide: output -->
```text
200
503
```

- **The time is checked when a thread takes the request,** so the 503 arrives when a thread is
  free, not after exactly half a second.
- **Each pool can have its own:** `http_cerver_pool (http_cerver, "reports", 2, queue_timeout=2000)`.
  Its `max_parked` limits the requests that wait for a place when its queue is full.
- **A client that asks for a large response and does not read it keeps its thread** until the send
  timeout, so the large downloads go in a pool of their own. With
  `http_cerver_set_send_pressure_relief (http_cerver, True)` one of those responses ends when another
  request waits and the other threads are in the same. It is off by default in cerver 2.4, as it can also
  end the one of a client that reads slowly.
- **The metrics have a thread of their own,** so they are answered when the others are busy.
- These limits need the event loops, the default of `http_cerver_configuration ()`.

## A stop that the balancer sees

A cerver that gets a `SIGTERM` closes its port, and a request that the balancer sends in that
moment fails. With `cerver_set_stop_delay (service, 2000)` it first says that it is leaving:
for two seconds the ready route answers 503 and everything else is still answered.

<!-- guide: run -->
```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/ready
kill -TERM "$(cat app.pid)"
sleep 0.5
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/ready
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/api/slow
```

<!-- guide: output -->
```text
200
503
200
```

- **A second signal ends the wait,** so Ctrl+C twice stops the service at once.
- **Use `cerver_run ()`.** With `cerver_start ()` in the main thread the signals do the same, but
  Python does not run their handlers until `cerver_start ()` returns, after the delay.
- **The times add up:** the stop delay, the seconds that the async handlers have to end
  (`stop_seconds` of `http_async.configure ()`) and the drain of the connections. What stops the
  process, like the `stop_grace_period` of a compose, needs more than the three together.
- **The delay has to be longer than what the balancer takes to notice:** the interval of its
  checks by the failures that it waits for. One that does not ask the ready route does not take
  the copy out, and the delay alone does not help it.
- **What the service does by itself ends after its requests.** `cerver_run ()` returns when no
  handler runs anymore, so that is where the workers end their queue: see
  [`examples/workers/orderly.py`](../examples/workers/orderly.py).
