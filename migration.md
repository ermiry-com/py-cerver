# From pycerver 1.x to 2.0

PyCerver 2.0 does not have the bindings of 1.x: a service is written with `HttpApp`, and cerver 3.0 does not have most of the C functions that they called.

## The service

| 1.x | 2.0 |
|---|---|
| `cerver_init ()`, `cerver_end ()` | Nothing, the first application does it |
| `http_cerver_configuration (name, port=…)`, `cerver_run (service)` | `app = HttpApp (port=…)`, `app.run ()` |
| The number of threads of the thpool | `threads=…` |
| `cerver_shutdown (service)` in a signal handler | Nothing, `run ()` has SIGINT and SIGTERM; `app.shutdown ()` from other code |
| `http_group (http_cerver, "api/items", …)` | `items = app.group ("/api/items")` |
| `http_route_create (REQUEST_METHOD_GET, b"api/items", handler)` | `@app.get ("/api/items")` |
| A `CFUNCTYPE` that is kept alive | A function, the application keeps it |

## The handler

It takes one argument, the context, in the place of `http_receive` and `request`.

| 1.x | 2.0 |
|---|---|
| `http_request_get_named_param_string (request, "id")` | `context.params["id"]` |
| `http_request_get_query_value_string (request, …)` | `context.query.get (…)` |
| `http_request_get_header (request, …)` | `context.header (…)` |
| `http_request_get_body (request)` | `context.body`, or `context.body_copy ()` to keep it |
| `http_request_get_body_json (request)` | `context.json ()` |
| `http_response_json_send (http_receive, status, value)` | `context.send_json (value, status)`, or to return the value |
| `http_response_send_file (http_receive, …)` | `context.send_file (path)` |
| `http_response_json_error_send (http_receive, status, message)` | `raise HttpError (status, message)` |
| `http_route_set_auth (…)` with a custom handler | `auth=function` in the group or in the route |
| The decoded data of the request | `context.user` |

## What changes in how it works

- An exception of a handler is logged and answered with 500.
- The authentication in Python runs after the body was received.
- `context.json ()` raises `ValueError` without a body or with one that is not valid, and returns any value of JSON, not only objects. In 1.x it was None in those cases.
- Nothing of a request can be used after its handler returns: it raises `HttpContextError`.

## What 2.0b-1 does not have yet

The JWTs and the sessions of cerver, the multipart uploads, the streams, the WebSockets, the client, TLS, the metrics, and everything that is not HTTP (the TCP cervers, the games, the workers).
