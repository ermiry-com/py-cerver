# Incompatibilities

The changes of each version that can break code built with the version before it, the newest first.
Unlike `CHANGELOG.md`, which only has the current version, every entry stays here.

## 1.5b-1 (from 1.4b-1)

1.5b-1 needs cerver 2.4 or a newer one of the 2.x line, its compiled packages bring cerver 2.4 inside, and
`import cerver` raises `CerverLibraryError` with an older one. The other changes are in the `incompatibilities.md` of
cerver, «2.4».

- **New:** `HttpCache` and the `cache` of a route, that keep the answers of a `GET` with event loops. No route has a cache
  by default, and one is not declared without its scope: `HttpCache.route ()` without `scope` is a `TypeError`.
- **New:** the `timeout_answer` of a route and the `answer` of `HttpGroup.timeout ()`, that answer 503 when the `timeout`
  ends while the handler runs, with event loops. The handler goes on in its thread, and what it sends later is discarded.
  They are off by default.
- **New:** `http_cerver_set_send_pressure_relief ()`, off by default in cerver 2.4, ends the response of a client that
  does not read when a request waits for a thread and all the threads of its pool but one wait for their clients. It can
  also end the one of a client that does read, slowly or by large pieces, so its limits are in the
  `incompatibilities.md` of cerver. `http_cerver_set_send_pressure_min_rate ()` changes the minimum and
  `http_cerver_get_send_pressure_cuts ()` counts them.

## 1.4b-1 (from 1.3b-1)

1.4b-1 needs cerver 2.3 or a newer one of the 2.x line, its compiled packages bring cerver 2.3 inside, and
`import cerver` raises `CerverLibraryError` with an older one. The changes of cerver 2.2.1, 2.2.2, 2.2.3 and 2.3 are in the
`incompatibilities.md` of cerver; these are the ones that a service can notice.

- **With event loops, a service with admin routes has one thread more:** the pool `admin` (`HTTP_POOL_ADMIN_NAME`), that
  answers them and the metrics when the other threads are busy. An authentication handler of the admin routes runs in it.
- **A second SIGINT or SIGTERM during `cerver_run ()` asks for the stop again,** as it does during a `cerver_start ()` of
  the main thread. `cerver_run ()` ignored it. In a cerver with a stop delay it ends the wait, and in one without it
  nothing changes.
- **`cerver_run ()` returns as soon as a cerver that fails to start does;** it took up to a second more.
- **A cerver that stops first accepts the connections that already wait in its port,** for up to 250 milliseconds, and
  answers them. They were reset. `cerver_set_stop_accept_timeout ()` changes it, with 0 it closes its port at once.
- **The 503 of a request that the cerver can not run asks its client to come back in 1, 2 or 3 seconds,** in turns, with
  event loops. Its `Retry-After` was always 1 in HTTP/1.1, and the one of HTTP/2 did not have it.
- **The response of a handler that works while the cerver is asked to stop says `Connection: close`.** Its connection was
  closed too, but without saying it.
- **With event loops, the messages of a WebSocket with compression that wait for its methods have a limit:** the methods
  get all of them, in the same order.
- **New:** `cerver_set_stop_delay ()`; the `timeout` of a route and `HttpGroup.timeout ()`, with
  `http_receive_time_left ()` and `http_in_time ()` for async handlers; `http_cerver_set_queue_timeout ()`, and the
  `queue_timeout` and the `max_parked` of `http_cerver_pool ()`. They are off by default.

## 1.3b-1 (from 1.2.4)

1.3b-1 needs cerver 2.2 or a newer one of the 2.x line: a 2.1 does not have the functions of the async handlers and the
live events, and `import cerver` raises `CerverLibraryError` with it. Its compiled packages bring cerver 2.2 inside. It
has everything of the stable 1.2, whose entries are below. The first three changes are of the new cerver; its other
changes are in the `incompatibilities.md` of cerver.

- **The uploaded files of a request that a before middleware stops are deleted when the request ends,** also without
  `http_cerver_set_uploads_delete_when_done ()`. A middleware that wants them calls
  `http_request_multi_part_keep_files ()` before it returns `HTTP_MIDDLEWARE_RESULT_STOP`.
- **With `http_web_socket_settings_set_loop_callbacks ()`, the messages of a WebSocket that arrived together run their
  methods for about a millisecond** before the loop goes on with its other connections. The rest run after that, in
  order.
- **A send of the main poll waits for a client that does not read for one second,** and then its connection is closed: the
  send timeout was the only limit before. The new `cerver_set_poll_send_timeout_milliseconds ()` changes it.
- **New:** handlers that are coroutines (`async def`), `http_async ()` and `http_async_handler ()`: they wait without a
  thread, in one loop of asyncio for the process. A request over the most that can wait is answered with 503.
- **New:** `http_after ()`, a function that runs once the request ended; the live events with Server-Sent Events
  (`http_event_stream_*`, `http_cerver_events_*`); and `http_receive_defer ()` with `http_receive_complete ()`, to answer
  a request from another thread.

## 1.2.4 (from 1.2.3)

1.2.4 takes the same cervers as 1.2.3. Nothing has to change in a service: five short functions of C keep the GIL while they
run, and nothing of what they do changes.

## 1.2.3 (from 1.2.2)

1.2.3 takes the same cervers as 1.2.2.

- **The compiled packages and the image bring cerver 2.1.3,** before it was the 2.1.1. Its other changes are in the
  `incompatibilities.md` of cerver.
- **The header of a part of a multipart/form-data request can have up to 16 params** (the name, the filename and the
  others of its `Content-Disposition`), and so can the `Content-Type` of the request. A request that goes over it in any
  of them is answered with 400 and its handler does not run.

## 1.2.2 (from 1.2.1)

1.2.2 needs cerver 2.1.1 or a newer one of the 2.x line: update both together, the compiled packages and the image have it.

- **A request has a limit of fields.** One with more than 4096 in its query, or in its form (a body with the type
  `application/x-www-form-urlencoded`), is answered with 400 and its handler does not run. `http_pairs_set_max ()` changes
  it for the whole process, 0 is no limit.
- **A cerver 2.1 is rejected** by `import cerver`, with an error that says what to install.

## 1.2.1 (from 1.2)

1.2.1 takes the same cervers as 1.2, from 2.1. Nothing has to change in a service.

- **A signal always stops a `cerver_start ()` of the main thread.** A SIGINT or a SIGTERM with a handler of
  `signal.signal ()` stops the cerver at once, and its handler is called when `cerver_start ()` returns, as before.
  Some signals were lost before, and the process went on until it was killed: one that arrived while the cerver
  started, and, with `CERVER_HANDLER_TYPE_THREADS`, one that arrived while clients connected all the time.
- **While `cerver_start ()` runs in the main thread, `signal.getsignal ()` returns another handler** for those two
  signals, the main thread blocks them, and `signal.set_wakeup_fd ()` is taken. All of it is as it was when it returns.
  A process that is forked from another thread in the meantime has the handlers of the application.
- **`cerver_start ()` is a function of Python.** It does not have `argtypes` nor `restype`; the function of ctypes is
  `cerver_start_wait ()`, that does what `cerver_start ()` did.

This did not change, and a service that creates processes has to know it: the threads of cerver block SIGINT and SIGTERM,
and a process that a handler of a request creates, with `subprocess`, `multiprocessing` or `os.fork ()`, starts with both
blocked. `terminate ()` does not stop it, `kill ()` does. The chapter [Deploy](guide/06-deploy.md) of the guide has an
executor whose processes stop.

## 1.2 (from 1.1.28)

1.2 needs cerver 2.1, and a pycerver 1.1 needs a cerver 2.0: update both together. This is everything that changes for a
service of the 1.1.28; the entries of the betas, below, have the history of each change, and much of it was already in
the 1.1. The chapter [From pycerver 1.1](guide/09-from-pycerver-1.1.md) of the guide does the update of a service.

- **A web cerver keeps its connections after their responses:** `http_cerver_configuration ()` creates it with
  `CERVER_HANDLER_TYPE_EVENTS`, and the 1.1 closed each connection. A client that reads until the cerver closes waits 128
  seconds: it uses the `Content-Length`, or it sends `Connection: close`. `http_cerver_set_keep_alive (http_cerver, False)`
  closes them like before, and `handler_type=CERVER_HANDLER_TYPE_THREADS` keeps the whole model of the 1.1, that is
  deprecated and logs a warning each time that it starts.
- **Eleven names are not in the package anymore:**
  - `RequestMethod` is `HttpRequestMethod`;
  - `http_abort_reason_string`, `http_client_state_string`, `http_header_string`, `http_range_type_string`,
    `http_stage_string`, `http_status_string` and `http_trusted_proxies_string` end in `_to_string`, and so do
    `http_request_method_str` (`http_request_method_to_string`) and `http_receive_status_str`
    (`http_receive_status_to_string`);
  - `http_method_str` was removed: `http_request_method_to_string` names every method;
  - all of them return `Undefined` for a value that does not exist, some returned the first name of their list.
- **With the event loops:**
  - `n_threads` are the handlers that run at once, not the connections, and with 0 the cerver does not start;
  - a request that waits `CERVER_DEFAULT_OVERLOAD_WAIT_TIMEOUT` seconds for a place in a full thpool is a 503
    (`cerver_set_overload_wait_timeout ()`);
  - the methods that decode the data of a JWT, and the ones that generate the names and the directories of the uploads,
    can run in the thread that reads the other connections: they must not wait;
  - the requests that a client sends together in a connection are all answered, in their order. Only the first one was.
- **`http_cerver_set_max_url_size ()` and `http_cerver_set_max_header_size ()` with 0 set the default,** 2^13 and 2^16
  bytes. In the 1.1 they removed the limit.
- **A request with another version of HTTP than the 1.x is an error,** it was answered like one of HTTP/1.1.
- **`http_endpoint_configure ()` has `pool`, `body_streaming`, `urgency` and `incremental` before `before`, `after` and
  `limiter`:** a call that gives those three by their position gives them by their name.
- **`REQUEST_METHOD_UNDEFINED` is 255,** it was 34, and `REQUEST_METHOD_SIZE` is 47, it was 29: there are more methods.
  `HTTP_ROUTE_METHODS_STRING_SIZE` is 512, it was 128.
- **The signals of the 1.1.29 are not in the 1.2, they come in the 1.2.1:** a `cerver_start ()` in the main thread can lose
  a SIGINT or a SIGTERM when many clients connect, like in the 1.1.28. `cerver_run ()` does not lose them.
- **New:** the event loops, HTTP/2, TLS, the WebSockets, the client of HTTP requests, the remote authentication
  (`http_auth_request ()`), the named pools, the health and the ready routes, the bodies that are read by pieces and the
  priorities of the responses.

## 1.2b-37 (from 1.2b-36)

1.2b-37 takes the same cervers as 1.2b-36, from 2.1b-41, and it is also for cerver 2.1. Nothing changes for a service: a
`cerver_run ()` that gets a SIGINT or a SIGTERM always stops.

## 1.2b-36 (from 1.2b-35)

1.2b-36 takes the same cervers as 1.2b-35, from 2.1b-41.

- **A schema has its own copy of each `field ()`.** To change the object that `field ()` returned after the class was
  created does not change the schema; the one of the schema is in its `http_fields`.
- **The text of the `TypeError` of a limit that is not of the type of its field is another one,** and it says if the
  limit is of the field or of its items.
- **New:** the `items` of `field ()`, the limits of each item of a list. The limits of a date are checked and are not
  in the OpenAPI document, like the ones of a field that is a date.

## 1.2b-35 (from 1.2b-34)

1.2b-35 takes the same cervers as 1.2b-34, from 2.1b-41. Check the first change before the update.

- **An authentication that returns `False` rejects.** With `callback_wrap ()`, an `HttpAuthenticationHandler`, an
  `HttpAuthResponseHandler` or a `Delegate` accepts only with the number 0. Check the functions that authenticate in
  your service: they return 0 to accept, and one that returns `False` to accept has to return 0. `True` rejects, as
  before.
- **While `Worker.delete ()` or `WorkerManager.delete ()` waits for a job, its object does not have its worker or its
  manager anymore.** A job that uses it then gets an error: `push ()` returns 1 and `state ()` returns
  `WORKER_STATE_NONE`. Before, the job that it pushed was accepted, and it could run or be lost.
- **A validator of a param, or an `on_upgrade` of a WebSocket, says no when it returns a generator, an iterator or a
  `Future`,** like when it is async.

## 1.2b-34 (from 1.2b-33)

1.2b-34 takes the same cervers as 1.2b-33, from 2.1b-41, and the library does not change. The files of the examples do:

- `examples/deployment/` moved to `examples/service/deployment/`, with two copies of the service behind nginx.
- `examples/service/` is another service, with accounts, organizations and their notes: it needs a MongoDB and the
  packages of its `requirements.txt`.

## 1.2b-33 (from 1.2b-32)

1.2b-33 takes the same cervers as 1.2b-32, from 2.1b-41. The library does not change: only the docstring of
`http_openapi ()`, that says where the admin routes are, the limits of time of the workflows, and the installation of
OpenSSL that builds the packages, that is tried again.

## 1.2b-32 (from 1.2b-31)

1.2b-32 needs cerver 2.1b-41 (its list is in the `incompatibilities.md` of cerver, «2.1b-41»): with an older one,
`import cerver` raises `CerverLibraryError`. Its compiled packages bring cerver 2.1b-41 inside.

- **A `Range` of a file is answered with a 206,** or with a 416 when the file does not have those bytes, in the static
  paths and in `http_response_send_file ()` with a 200. It was a 200 with the whole file, that is still the answer to
  several ranges or to an `If-Range` of another version.
- **The entity tag of every file changes once, and it is a strong one,** or a weak one for a file that was modified in the
  last two seconds. The same file has another one in each replica of a service, so a client that goes to another
  replica gets the whole file again.
- **A request of HTTP/2 is authenticated before its body is received,** like in HTTP/1.1. An authentication handler that
  reads the body needs `authentication_with_body`. With `http_limiter_set_max_concurrent ()`, it takes its place then.
- **`http_cerver_is_ready ()` returns `False` for a cerver that has not started.** It returned `True`.
- **The exceptions of the methods of a WebSocket and of its `on_upgrade` go to the log of cerver;** they were printed. The
  log writes nothing without `cerver_init ()`.
- **The exceptions that `http_json` logs go through `cerver_log_traceback ()`,** with the same text as before.
- **New:** the metrics of the application (`http_metric_counter ()`, `http_metric_gauge ()`, `http_metric_histogram ()`
  and their `http_cerver_metric_*`, with `http_metric_add ()`, `http_metric_set ()` and `http_metric_observe ()`), the
  trace of a request (`http_cerver_set_trace_context ()`, `http_request_get_trace_id ()`), the log in JSON
  (`cerver_log_set_format ()`), `cerver_log_traceback ()`, and `http_static_path_set_cache_control ()` and
  `http_static_path_set_precompressed ()`.

## 1.2b-31 (from 1.2b-30)

1.2b-31 takes the same cervers as 1.2b-30, from 2.1b-40. Its compiled packages bring cerver 2.1b-40 inside.

- **libcerver is looked for in a new order:** the path in `CERVER_LIBRARY`, `/usr/local/lib/libcerver.so`, the name
  `libcerver.so` as the system linker finds it, and at last the library of a compiled package. Before, the third step
  asked `ctypes.util.find_library ()`, that only knows the cache of `ldconfig`.
- **With cerver already installed nothing changes:** a library in `CERVER_LIBRARY` or in `/usr/local/lib` is still the
  one that is used, also with a compiled package, and one that is older than the package needs is still a
  `CerverLibraryError`. The library of the package is used only when there is no other that can be loaded: one that
  only the system linker finds, and that can not be loaded, gives its place to it.
- **A library in `LD_LIBRARY_PATH` is found now.** Before it was only found through `CERVER_LIBRARY`. If it is an old
  one, `import cerver` raises `CerverLibraryError` with its path, where before the next library was used.
- **With a compiled package, a library that can not be loaded is an error:** a `CERVER_LIBRARY` that does not exist, or
  a `/usr/local/lib/libcerver.so` of another architecture, raises `CerverLibraryError`; the library of the package
  does not take its place. Without a compiled package this does not change.
- **The cerver of the compiled packages is built without `CURL=1` and without `ZLIB=1`:** `http_auth_request ()` always
  returns 1, and neither the responses nor the messages of the WebSockets are compressed. A service that uses them needs
  its own cerver.
- **The compiled packages need the OpenSSL 3 of the system** (`libssl.so.3`) and glibc 2.34 or newer. Fedora 45 has a
  newer OpenSSL, and the 3 is in `openssl3-libs`. Alpine has no compiled package.
- **`HttpJson` with `once` raises `TypeError` above a signature:** `@http_signed_request` and `@http_signed_url` go above
  it, so the signature is checked before a response that was kept.
- **The endpoints of an MCP server have their own `max_body_size`,** 4 bytes for each character of `body_max`: a bigger
  body is answered 413 before the authentication. It replaces the limit of the group and of the cerver, also a smaller
  one; with `max_body_size=None` they have theirs. `body_max` is a whole number, more than zero, whose bytes fit in C.
- **The `Origin` of an MCP server is compared complete:** one with a final `/`, `?` or `#`, or with its scheme in upper
  case, does not enter; no browser sends them.
- **A tool of an MCP server without a schema** tells up to 64 of the arguments that it does not have, with the first 64
  characters of each name.
- **`Settings.load ()` reports a value that is not a text as a problem;** with an environment of your own,
  `setting_str ()` returned it as it was.
- **Adding a middleware to a group or to a route raises `RuntimeError`** when cerver could not add it.
- **`HttpBeforeMiddleware`, `HttpDecodeData` and `SessionIdGenerator` have their own type since 1.2b-30,** they are not the
  `CFUNCTYPE` with the same arguments anymore.
- **New:** `CERVER_LIBRARY_LINKER_NAME` and `CERVER_LIBRARY_PACKAGED_PATH` in `cerver.lib`.

## 1.2b-30 (from 1.2b-29)

1.2b-30 takes the same cervers as 1.2b-29, from 2.1b-40. What 1.2b-29 had changes in two things:

- **What decides if a request is let in says no when it fails:** a `before` middleware that raises, or that returns
  something that is not a number or None, answers a 500 and its handler does not run, nor after a middleware that
  already sent a response. With `callback_wrap ()`, so do an `HttpAuthenticationHandler`, an `HttpParamValidate`, a
  `Delegate`, a `FileUploadHandler`, a `ConnectionCustomReceive`, an `HttpAuthResponseHandler` and an
  `HttpWebSocketOnUpgrade`, where only a 0 accepts (a validator and an upgrade, any true value); an
  `HttpDecodeData` and a `SessionIdGenerator` that fail give None, and an `HttpLimiterKey` that fails does not limit.
  The log has the type of the exception.
- **An `async` `on_upgrade` of `web_socket_handlers ()` answers a 500:** it accepted every connection, without running.
- **The image of the tests has `redis-server`** and `tests/requirements.txt` has `redis`: the tests of the requests that
  never run twice start their own Redis, and they fail without it. The package does not import `redis`.
- **`HttpResult` has two more attributes,** `fields` and `body`, with what was answered once its response is created.
- **A handler with `HttpJson (once=...)` can not be `async`:** it raises a `TypeError` when it is decorated.
  One that returns what has to be awaited, like an `async` handler below another decorator, gets a 500 and its key is
  free again.
- **A body that is read by pieces is told by its `Content-Length`:** with the same `Idempotency-Key`, two bodies of the
  same length, or two without it, are the same request.
- **New:** `ServiceClient`, `ServiceBreaker`, `ServiceResponse`, `ServiceError` with `ServiceTimeout`,
  `ServiceUnavailable` and `ServiceResponseTooBig`, `service_deadline`, `HttpIdempotency`, `HttpIdempotencyStore`,
  `HttpIdempotencyMemoryStore`, `HttpIdempotencyRedisStore`, `http_idempotency_fingerprint`, `http_json_response` and
  the `once` argument of `HttpJson`, all in `cerver.http`. They use only the standard library.

## 1.2b-29 (from 1.2b-28)

1.2b-29 takes the same cervers as 1.2b-28, from 2.1b-40, and nothing that existed changes:

- **New:** `cerver.http.mcp`, with `HttpMcp`, `McpRejection`, `McpToolError` and the functions of the protocol. It is
  not imported by `cerver.http`: a service that does not use it does not load it.
- **An MCP server is only as closed as its authentication:** `HttpMcp.mount ()` does not start without one, answers 401
  when it returns nobody and 503 when it fails, and lets in any other value that it returns.
- **The suite needs the official client of the protocol,** `mcp==2.4.0` in `tests/requirements.txt`: rebuild the image of
  the tests. `tests/run.sh` sets `MCP_CLIENT_REQUIRED=1`, so a run without it fails instead of skipping its tests. The
  client does not have a version for Python 3.10: there its tests are skipped, and the ones of the protocol run.
- **`Settings.load ()` reports a `NAME_FILE` that is not a text as a problem;** with an environment of your own it was a
  `TypeError`.

## 1.2b-28 (from 1.2b-27)

1.2b-28 needs cerver 2.1b-40 (its lists are in the `incompatibilities.md` of cerver, «2.1b-39» and «2.1b-40»): with an
older one, `import cerver` raises `CerverLibraryError`.

- **A static path does not serve its hidden files:** a file or a directory that starts with a dot is answered like one
  that does not exist, except `/.well-known`. `http_static_path_set_hidden_files (static_path, True)` serves them.
- **A download that fails after its first bytes is cut:** `http_response_stream_send ()`, `http_response_csv_send ()` and
  `http_response_zip_send ()` end the connection without the end of the body, so the client gets an error and not a body
  that looks complete; in HTTP/2 only the stream is reset. The connection of an HTTP/1.0 client is reset, and it can lose
  bytes that were already sent: a proxy like nginx needs `proxy_http_version 1.1`.
- **All the headers of a response have a max size,** 16384 bytes by default, and one that does not fit is not added:
  `http_cerver_set_max_response_headers_size ()` changes it.
- **Each cerver of a process sends its own headers of `http_cerver_add_responses_header ()`,** also in the responses that
  are compiled before they are sent.
- **`http_multi_part_get_total_wrote ()` stops at 4294967295** for a file of more than 4 GB;
  `http_multi_part_get_saved_size ()` has its size.
- **A files cerver ends the uploads that are too slow:** the default upload handler asks for 1024 bytes per second, besides
  4 receive timeouts. `file_cerver_set_min_receive_rate ()` changes it, but pycerver does not have a function that gets
  the `FileCerver` of a cerver yet.
- **`client_broadcast_to_all_avl ()` only sends to a node that is in the tree of the cerver:**
  `cerver_broadcast_to_all_clients ()` is the new function that sends to every client.
- **`http_response_header_add_with_name ()` and `http_response_header_set_with_name ()` return 1 for `Connection`,
  `Content-Length` and `Transfer-Encoding`,** that only cerver sets, and the response does not change.
- **New:** the limiters (`http_cerver_limiter_create ()`), the health listener (`http_cerver_set_health_listener ()`) and
  `http_response_stream_abort ()`.

## 1.2b-27 (from 1.2b-26)

1.2b-27 takes the same cervers as 1.2b-26, from 2.1b-38. Nothing that 1.2b-26 had changes for a service, and these
are worth knowing:

- **`http_request_get_body_json ()` returns `None` for a body with thousands of levels,** like for any other body that
  is not a JSON object; before, it raised a `RecursionError` and the request was answered with a 500. The same for
  the data of a token, in `http_request_get_decoded_json ()`.
- **`cerver_teardown ()` is a function of Python** that calls the one of cerver, and before it forgets what the package
  remembers of the cerver. It takes the same argument and returns the same value.
- **An `HttpGroup` remembers its routes** while it lives: the method, the path, the function and the settings of each
  one. `HttpGroup (group)` still works, and it has three more optional arguments.

- **New:** `HttpSchema`, `field`, `http_body`, `http_query`, `http_response`, `http_openapi`, `http_openapi_schema`,
  `SignatureKeys`, `signed_url`, `http_signed_url`, `signed_request_headers` and `http_signed_request` of pycerver
  1.1.15, all in `cerver.http`. They use only the standard library. The tests of the document need
  `openapi-spec-validator`, that is in `tests/requirements.txt`.

## 1.2b-26 (from 1.2b-25)

1.2b-26 takes the same cervers as 1.2b-25, from 2.1b-38, and nothing that existed changes:

- **New:** `cerver.settings`, with `Settings`, `Secret` and the `setting_*` functions of pycerver 1.1.14. It uses only
  the standard library, but `import cerver.settings` loads libcerver like the rest of the package.

## 1.2b-25 (from 1.2b-24)

1.2b-25 takes the same cervers as 1.2b-24, from 2.1b-38, and nothing that existed changes:

- **New:** `http_json`, `HttpJson`, `HttpResult`, `HttpError` and `HTTP_JSON_RESPONDED`, for the handlers that return
  their data. A handler that sends its own response does not change.
- **New:** `http_response_stream_send ()`, `http_response_csv_send ()`, `http_response_zip_send ()` and
  `http_content_disposition ()`. **A download that fails after its first bytes looks complete to its client:** cerver ends
  the stream. The error is in the log.
- **New:** `http_response_fields ()`, `http_response_fields_have ()` and `http_response_fields_add ()`, the headers of a
  response from a dict, with any name but the ones that cerver sets (Connection, Content-Length, Server and
  Transfer-Encoding).
- **New:** `cerver.testing`, with `HttpTestClient`, and `WorkerHealth` in `cerver.threads`.

## 1.2b-24 (from 1.2b-23)

1.2b-24 binds cerver 2.1b-38: how the connections and the clients end, and the settings of TLS (its list is in the
`incompatibilities.md` of cerver, «2.1b-38»). No name of pycerver changes or goes away:

- **`import cerver` needs cerver 2.1b-38 or newer,** with an older one it raises `CerverLibraryError`.
- **`tls_settings_set_early_data ()` returns 1, and nothing changes, with more than `TLS_EARLY_DATA_MAX_SIZE` (65536)
  bytes,** and 0 when the value was kept. Before, it returned `None`: check it with `== 0`.
- **`client_drop ()` and `client_connection_drop ()` can return before the client is deleted:** while the cerver
  receives from its connections they are asked to end, and the last of their threads deletes it. What the
  `delete_data` of its data uses must not be released after the call.
- **`lobby_create ()` returns `None` for a client that is in a lobby,** and with `lobby_join ()`, that returns 1, for a
  client that is ending. The action of `CERVER_EVENT_LOBBY_LEAVE` can join the client to another lobby, the one of
  `game_type_set_on_lobby_leave ()` can not.
- **The actions of `CERVER_EVENT_CLIENT_SUCCESS_AUTH`, `CERVER_EVENT_CLIENT_CONNECTED` and
  `CERVER_EVENT_CLIENT_NEW_CONNECTION` can end their connection, drop their client or take the connection out of it**
  (unless they created a lobby with it or joined it to one), in a TCP cerver and without their own thread. The events
  that follow are not triggered, and a client without more connections is deleted when the actions return: it must not
  be used after them.
- **`CERVER_EVENT_CLIENT_DISCONNECTED` is triggered once,** and the client is deleted with its last connection: the
  `delete_data` of its data can run after the event, and in another thread. It is the same for the admins.
- `client_remove_connection_with_sock_fd ()` returns `CLIENT_CONNECTIONS_STATUS_ERROR` for a socket that a client
  with other connections does not have.
- **The packets that follow an authentication are handled,** in order, by the one that receives from the connection
  next.
- A token whose connection has no place in the poll is answered with an error, and `CERVER_EVENT_CLIENT_FAILED_AUTH` or
  `CERVER_EVENT_ADMIN_FAILED_AUTH` is triggered.
- `CERVER_EVENT_ADMIN_NEW_CONNECTION` has the client of the admin.
- A connection that has not authenticated is closed with a corrupted stream, also with `cerver_set_receive_resync ()`.
- `http_response_compile ()` returns 1 when the header of the response could not be allocated, and a request whose
  response has no header is answered with a 500.
- **A session of TLS is only resumed with the same server name,** and with early data one of TLS 1.3 is used only
  once. The clients of the sessions of before have one whole handshake.
- **`cerver_tls_set_reload_watch ()` also reloads when the files of the authorities change,** and a private key with a
  password is an error in the start and in a reload: the password is not asked for in the terminal.
- `ocsp_failures` of `TlsStats` does not count the certificates without a responder.
- **New:** `TLS_EARLY_DATA_MAX_SIZE` and `TLS_TICKET_KEYS_MAX`, the keys of a file of `tls_settings_set_ticket_keys ()`
  that are used; the ones after them are not read.

## 1.2b-23 (from 1.2b-22)

1.2b-23 binds cerver 2.1b-37 (its list is in the `incompatibilities.md` of cerver, «2.1b-36» and «2.1b-37»). No name
of pycerver changes or goes away:

- **`import cerver` checks the version of `libcerver.so`:** with one older than 2.1b-37 it raises `CerverLibraryError`,
  an `ImportError` with the version that is needed, the one that was found and its path. Before, an older one could be
  loaded, or failed with an `AttributeError`. Install cerver 2.1b-37 and pycerver 1.2b-23 together.
- **A multipart request to a route or an endpoint without `HTTP_ROUTE_MODIFIER_MULTI_PART` is answered with a 415,** and
  its handler does not run, also for a form that only has values, like the one of `curl -F`: declare it with
  `modifier=HTTP_ROUTE_MODIFIER_MULTI_PART` in its decorator, or with `http_group_set_modifier ()` for all the endpoints
  of a group. The children of a route do not take its modifier. An endpoint with `body_streaming` also needs it.
- **A multipart body that ends before its last boundary is a 400,** and its handler does not run.
- **The type of a request is compared without case and without its parameters:** `http_request_content_type_is_json ()`
  is `True` for `application/json; charset=utf-8`, and `http_request_get_content_type ()` finds its type.
- **`http_response_send_file ()` and `http_response_handle_video ()` return 1 for a path that is not a regular file or
  can not be opened, without a response:** a handler that does not send another one is answered with 500.
- **`cerver_teardown ()` returns 1 in a thread of a lobby or with the lock of the game cerver,** and waits for the
  lobbies of a game cerver without a timeout. `lobby_teardown ()` can be called in the actions of a game type, and the
  players are released with their lobby.
- **A connection that is taken out of its client** (`client_connection_unregister ()`, `client_connection_remove ()`)
  **belongs to the caller,** that releases it with `connection_delete ()` before `client_teardown ()`.
- **A method of `cerver_event_on ()` or `cerver_error_on ()` with `drop_after_trigger=True` runs only once:** it is
  unregistered before it runs, so it can register another one for the same event.
- **`client_connect ()` returns 1 with a TCP connection that is not of the client,** when one of them has TLS.
- **`url_parse ()` returns `None` for a URL without a path whose query does not fit in `HTTP_URL_TARGET_SIZE`** with the
  `/` that goes before it: the longest one has 2046 bytes with its `?`.
- `http_request_content_type_is_multi_part ()` compares the type without its parameters, like cerver.
- **`http_request_get_n_files ()` and `http_request_get_n_values ()` count more than 255 parts:** with an older pycerver
  or an older cerver, 256 files are returned as 0.
- **New:** `cerver_version_get ()`, the version of the library that is loaded, and `CERVER_MINIMUM_VERSION` in
  `cerver.lib`. `PYCERVER_CERVER_VERSION` has the same value.

## 1.2b-22 (from 1.2b-21)

1.2b-22 binds cerver 2.1b-35: the files of the static paths, the files that are received, the HTTP client and the
remote authentication (its list is in the `incompatibilities.md` of cerver, «2.1b-35»). No name of pycerver changes or
goes away:

- **`http_cerver_configuration ()` creates a cerver with `CERVER_HANDLER_TYPE_EVENTS`,** and not with
  `CERVER_HANDLER_TYPE_THREADS`, when it does not get a `handler_type`. `handler_type=CERVER_HANDLER_TYPE_THREADS` keeps
  the cerver of before, that logs a warning each time that it starts. For a service that did not give one:
  - `http_auth_request ()` can return `HTTP_AUTHENTICATION_PENDING`, and not the result of the authentication: its
    `on_response` runs later, after the handler returned, it and its data are kept until then;
  - its connections are kept after their responses, a client that read until the end of the connection waits for the
    keep alive timeout; `http_cerver_set_keep_alive (http_cerver, False)` closes them like before;
  - it does not start with `n_threads=0`: the handlers need the threads of the thpool;
  - `n_threads` are the handlers that run at once, not the connections, that are `CERVER_DEFAULT_MAX_CONNECTIONS` at
    most;
  - a request that waits `CERVER_DEFAULT_OVERLOAD_WAIT_TIMEOUT` seconds for a place in a full thpool is a 503
    (`cerver_set_overload_wait_timeout ()`), the cerver does not stop accepting. With
    `CERVER_OVERLOAD_POLICY_REJECT` the 503 is the answer of a request, and not of a connection that was only accepted;
  - the requests take their places in the thpool when they are complete, not in the order of their connections;
  - the methods that decode the data of a JWT and the ones that generate the names and the directories of the uploads
    can run in the I/O thread, that reads no other connection until they return: they must not wait;
  - the named pools start their threads, the event loop answers the health and the ready routes, and a WebSocket does
    not have a thread of its own;
  - with HTTP/2 a send that returned does not mean that the client has the bytes, they wait in memory for it
    (`max_stream_output` and `max_output` of `Http2Settings`).
- **An authentication handler must return the value of `http_auth_request ()` as it is,** also in a service that already
  used the event loops: when it is `HTTP_AUTHENTICATION_PENDING`, with any other value the request is rejected with 401.
- **New:** `http_request_client_set_unclean_close ()`. A response over TLS without Content-Length nor chunks, whose
  server closed the connection without a close_notify, is now a `HTTP_REQUEST_CLIENT_ERROR_RECEIVE`; `True` takes it as
  complete, like before.
- **A file of a static path is not served when its path is the one of an endpoint** for the method of the request, nor
  with a url that has an empty segment, "." or "..".
- **A file that is received and fails with bytes still to come ends its connection.**
- **`CERVER_EVENT_CLIENT_FAILED_AUTH` and `CERVER_EVENT_ADMIN_FAILED_AUTH` do not have a connection when it used the
  last of its tries:** a method of `cerver_event_on ()` gets `None`, and checks it before it gives it to a function.
- **1.2b-22 needs 2.1b-35:** against an older `libcerver.so` without the new function `import cerver` fails with an
  `AttributeError`.

## 1.2b-21 (from 1.2b-20)

1.2b-21 binds cerver 2.1b-34, the bodies of HTTP/1.1 that are read by pieces in the event loops (its list is in the
`incompatibilities.md` of cerver, «2.1b-34»). No name of pycerver is new, changes or goes away:

- **An event loop gives the body of a request of HTTP/1.1 by pieces** to an endpoint with `body_streaming`, that got it
  whole until now: `http_request_get_body ()` returns NULL in its handler and in its authentication, and
  `http_request_body_stream ()` gives several pieces. The errors of the body, like a client that leaves, are raised in
  the handler, that runs before the body is complete and keeps its thread while the client sends.
- **An event loop closes the connection of a handler that did not read the body to its end,** after the response, like
  the threads.
- **1.2b-21 also imports with 2.1b-33,** where an event loop still gives the body whole.
- **The threads are still the default of `http_cerver_configuration ()`,** `CERVER_HANDLER_TYPE_THREADS`.

## 1.2b-20 (from 1.2b-19)

1.2b-20 binds cerver 2.1b-33, the priorities of the responses of HTTP/2 (its list is in the `incompatibilities.md` of
cerver, «2.1b-33»). No name of pycerver changes or goes away:

- **New:** `http_response_set_priority ()`, `http_endpoint_set_priority ()` and `http_group_set_priority ()`, `urgency`
  and `incremental` in `http_endpoint_configure ()` and in the decorators, `HTTP2_PRIORITY_URGENCIES` and
  `HTTP2_PRIORITY_DEFAULT_URGENCY`. An urgency out of its range is a `ValueError` in the decorators; the functions of
  the endpoints and the groups ignore it.
- **The responses of a connection of HTTP/2 leave in the order of their priorities,** with the `priority` header that
  a client sent too: code that depended on the order of the responses sets their priorities. A `priority` header that a
  handler already added to its response is now used.
- **`Http2Settings` has one more field, `goaway_timeout`,** with `HTTP2_DEFAULT_GOAWAY_TIMEOUT`: settings that are not
  created with `http2_settings ()` have to set it, 0 sends only the last GOAWAY.
- **A connection of HTTP/2 that ends without an error sends two GOAWAY frames:** a cerver whose clients do not answer
  the PING between them can take up to `goaway_timeout`, a second by default, longer to stop. One that drains with
  `CERVER_DRAIN_POLICY_REJECT` still sends only the last one.
- **A connection of an event loop can keep up to twice `max_output`** when its responses have different urgencies.
- **The event loops open WebSockets over HTTP/2:** a client that asks for one in a stream does not get a 501 anymore.
- **A web cerver with HTTP/2 and `CERVER_HANDLER_TYPE_THREADS` also logs the warning of the threads** each time that it
  starts. The threads are still the default of `http_cerver_configuration ()`, only they give the body of a request of
  HTTP/1.1 by pieces.
- **`http_response_set_data ()` and `http_response_set_header ()` do not copy what they get,** and their documentation
  said the opposite: the response frees it, so the bytes of Python ended the process. Now they only take an address
  (an int or a `c_void_p`) and the rest is a `ctypes.ArgumentError`; `http_response_set_data_ref ()` takes the bytes.
- **1.2b-20 needs 2.1b-33:** against an older `libcerver.so` without the new functions `import cerver` fails with an
  `AttributeError`. 1.2b-18 and 1.2b-19 can not be used with 2.1b-33: cerver writes out of their `Http2Settings`.

## 1.2b-19 (from 1.2b-18)

1.2b-19 binds cerver 2.1b-32, HTTP/2 in the event loops (its list is in the `incompatibilities.md` of cerver,
«2.1b-32»):

- **A cerver with `CERVER_HANDLER_TYPE_EVENTS` serves HTTP/2:** until now it did not start with
  `http_cerver_set_http2 ()`. One with `CERVER_HANDLER_TYPE_POLL` still does not start.
- **The event loops do not open WebSockets over HTTP/2 yet,** only the ones of HTTP/1.1: a client that asks for one in a
  stream gets a 501. A service that needs them keeps `CERVER_HANDLER_TYPE_THREADS`, that is still the default of
  `http_cerver_configuration ()`.
- **`Http2Settings` has three more fields,** `max_buffered_size`, `max_stream_output` and `max_output`, with the
  `HTTP2_DEFAULT_*` of each one: settings that are not created with `http2_settings ()` have to set them, the last two
  can not be 0, and a `max_buffered_size` of 0 has no limit.
- **The largest body of HTTP/2 that is kept in memory is `max_buffered_size`,** 2^25 bytes by default, instead of 2^24:
  a larger one is a 413, unless its endpoint has `body_streaming`. It is the limit of all the requests of a connection,
  in both models: a client that uploads several bodies at once can see some of them wait, and one that waits longer than
  the request timeout is reset.
- **In the event loops a send that returned does not mean that the client has the bytes:** they wait in memory for it. A
  handler that sends more than `max_stream_output` waits until its client takes a part, and its send fails when the send
  timeout ends.
- **A request of HTTP/2 that waits too long for a place in its pool is a 503** in the event loops, like one of HTTP/1.1.
- **With the event loops, cerver releases the sockets of the requests of `http_auth_request ()` when the loop ends its
  step.**
- **1.2b-19 needs 2.1b-32:** `Http2Settings` has another size, so against an older `libcerver.so` its last fields are
  not filled, and 1.2b-18 can not be used with 2.1b-32: cerver writes out of its `Http2Settings`.

## 1.2b-18 (from 1.2b-17)

1.2b-18 binds cerver 2.1b-31, HTTP/2 without its bridge and the bodies that are read by pieces (its list is in the
`incompatibilities.md` of cerver, «2.1b-31»). **Names of pycerver go away, the ones that cerver removed:**

- **`cerver.http.http2.bridge` is gone:** `Http2BridgeError`, `HTTP2_BRIDGE_ERROR_*`, `http2_bridge_error_to_string ()`,
  `http2_bridge_error_description ()` and `http2_request_writer_*`. Nothing replaces them.
- **`HTTP2_DEFAULT_MAX_REQUEST_SIZE` and `Http2Settings.max_request_size` are gone:** the limit of the body of a request
  of HTTP/2 is the one of its endpoint, `max_body_size`, like in HTTP/1.1. A field that is set by its old name is only
  an attribute of the Python object, cerver never gets it.
- **New:** `body_streaming` in `http_endpoint_configure ()` and in the decorators, `http_request_body_stream ()`, that
  gives the pieces of a body, with `http_request_body_read ()`, `http_request_body_is_streaming ()`,
  `http_endpoint_set_body_streaming ()`, `http_group_set_body_streaming ()` and `HTTP_REQUEST_BODY_PIECE_SIZE`. In
  HTTP/1.1 it needs `CERVER_HANDLER_TYPE_THREADS`: with event loops the body is whole, in one piece.
- **New:** the trailers of a request, `http_request_get_trailers_count ()`, `http_request_get_trailer ()` and its helper
  `http_request_trailer ()`; `http_request_get_protocol_version ()` and `http_request_get_scheme ()`.
- **`libcerver.so` is loaded with `use_errno`:** `ctypes.get_errno ()` has the errno of the last call to cerver.
- **1.2b-18 needs 2.1b-31:** the package binds every function when it is imported, so against an older
  `libcerver.so` without the new functions `import cerver` fails with an `AttributeError`. It is the same for 1.2b-13 to
  1.2b-17 with 2.1b-31, that does not have the functions of the bridge: cerver and pycerver are updated together.

## 1.2b-17 (from 1.2b-16)

1.2b-17 binds cerver 2.1b-30, the listeners of a cerver with their own TLS (its list is in the `incompatibilities.md`
of cerver, «2.1b-30»). No name of pycerver changes or goes away:

- **A client with TLS only looks for the name of its cerver in the alternative names of the certificate**
  (`subjectAltName`), never in its common name: a certificate without them does not verify anymore. It is for
  `client_set_tls ()`, `http_request_client_set_tls ()` and `http_web_socket_client_set_tls ()`.
- **A cerver that verifies its clients does not start when it can not read the folder of `tls_settings_set_ca ()`.**
- **`cerver_tls_reload ()` also reloads the TLS of the listeners**, and returns 1 when one of them failed.
- **The time of `cerver_set_drain_timeout ()` is shared by all the steps of the drain**, each one had it complete: a
  cerver that needed more than it to stop has to set a longer one. The connections that did not finish still have a
  grace of 4 seconds after it.
- **The headers of each part of a multipart are limited by `http_cerver_set_max_header_size ()`** (64 KB by default): a
  larger part is answered with 431.
- **In a cerver with static paths, a GET with a file extension that no static path has** is answered like any other
  request: it can be a 405, or a 308 with `HTTP_TRAILING_SLASH_REDIRECT`, instead of the catch all route.
- **New:** `cerver_listener_add ()` and its helper `listener_add ()`, `cerver_get_n_listeners ()`,
  `cerver_listener_get_port ()`, `cerver_listener_get_accepted ()`, `connection_get_listener ()` and
  `CERVER_LISTENER_MAIN`; `http_group_set_listener ()`, `HttpGroup.listener_set ()` and the `listener` of a group;
  the `cerver_listener_*tls*` functions; `http_cerver_set_https_redirect ()`, `http_cerver_set_hsts ()`,
  `HTTP_HTTPS_PORT` and `HTTP_HSTS_PRELOAD_MAX_AGE`; `thpool_drain_until ()`.
- **A connection of TLS with many records without data, also with some data between them, does not hold its event loop
  anymore:** from cerver 2.1b-23 to 2.1b-29 with event loops, and from 2.1b-22 to 2.1b-29 in the cervers that are not
  web with `CERVER_HANDLER_TYPE_POLL`.
- **The deadlines of a request also apply with TLS as they do without it** in the cervers with `CERVER_HANDLER_TYPE_THREADS`
  and `CERVER_HANDLER_TYPE_POLL`: bytes without data for the request do not make its thread wait past them.
- **A connection of TLS whose peer does not read the answers of TLS** (key updates, alerts) is closed once more than 64 KB
  of them wait; the responses of the application do not count.
- **1.2b-17 needs 2.1b-30:** the package binds every function when it is imported, so against an older
  `libcerver.so` without the new functions `import cerver` fails with an `AttributeError`.

## 1.2b-16 (from 1.2b-15)

1.2b-16 binds cerver 2.1b-29, the warnings of what the 2.1 deprecates (its list is in the `incompatibilities.md` of
cerver, «2.1b-29»), with what pycerver 1.1.8 already had in the stable line. No name of pycerver changes or goes away:

- **A web cerver logs a warning each time that it starts** when it has routes of the first routes API
  (`http_route_create ()` with `http_cerver_route_register ()`, or the helper `http_create_route ()`), and when it
  uses `CERVER_HANDLER_TYPE_THREADS` without HTTP/2. `http_cerver_configuration ()` still uses the threads by default,
  so a service that does not give its `handler_type` logs it: `handler_type=CERVER_HANDLER_TYPE_EVENTS` uses the
  event loops. Both still work.
- **New:** `HTTP_CONTENT_TYPE_MOV` and `HTTP_CONTENT_TYPE_MKV`, `http_cerver_set_video_chunk_size ()` and
  `http_response_add_whitelist_cors_header_from_cerver ()`; `http_response_add_whitelist_cors_header ()` and
  `_from_origin ()` are deprecated in cerver.
- **The web examples use the event loops.**
- **1.2b-16 needs 2.1b-29:** the package binds every function when it is imported, so against an older
  `libcerver.so` without the new functions `import cerver` fails with an `AttributeError`.

## 1.2b-15 (from 1.2b-14)

1.2b-15 binds cerver 2.1b-28, the WebSockets over HTTP/2 and the client of HTTP requests (its list is in the
`incompatibilities.md` of cerver, «2.1b-28»). No name of pycerver changes or goes away:

- **`cerver.http.clients` is new**, and `cerver.http` exports its names: the `http_request_client_*` functions, their
  `HTTP_REQUEST_CLIENT_*` constants and the helpers `request_client_request`, `request_client_send` and
  `request_client_body`. A module that does `from cerver.http import *` gets these names too.
- **New:** the parts of an absolute url (`HttpUrl`, `http_url_parse ()`, `http_url_authority ()`,
  `http_url_scheme_to_string ()`, `HTTP_URL_SCHEME_*`, and the helpers `url_parse` and `url_authority`);
  `http_web_socket_client_set_http2 ()`; `http2_request_writer_is_tunnel ()`.
- **A cerver that serves HTTP/2 takes the WebSockets of its streams** (the extended CONNECT of RFC 8441): their
  methods, also the ones in Python, run in the thread of their connection of HTTP/2 and block its other streams
  while they run; only `on_open` runs in the thread of its request.
- **The WebSocket client rejects a url with user information** (`ws://user@host/`).
- **The filename and the value of a part of a multipart are whole**, like in pycerver 1.1.8: cerver cut them at 255
  bytes. The name of a saved file is shortened to `HTTP_MULTI_PART_SAVED_NAME_MAX_SIZE`, and
  `HTTP_MULTI_PART_FILENAME_SIZE` and `HTTP_MULTI_PART_VALUE_SIZE` are deprecated.
- **New:** `http_multi_part_get_original_filename ()` and `_len ()`, and the key `"client"` of
  `http_multi_part_get_file ()` with the filename as the client sent it (`"original"` is still the sanitized one).
- **1.2b-15 needs 2.1b-28:** the package binds every function when it is imported, so against an older
  `libcerver.so` without the new functions `import cerver` fails with an `AttributeError`.

## 1.2b-14 (from 1.2b-13)

1.2b-14 binds cerver 2.1b-27, the sync with the core of the 2.0b-81 (its list is in the `incompatibilities.md` of
cerver, «2.1b-27»). Only additions, the ones of pycerver 1.1.6 and 1.1.7 of the stable line:

- **New:** `cerver_set_stats_requests ()`, `client_request_cerver_stats ()` and
  `client_request_cerver_stats_with_fields ()`, with `CERVER_PACKET_TYPE_STATS`, the `CerverStatsSummary` of
  `CLIENT_EVENT_CERVER_STATS`, the `CerverStatsRequest` and the `CERVER_STATS_FIELD_*` bits;
  `cerver_set_receive_resync ()` and `client_set_receive_resync ()`. All are off by default.
- **The setters of the data of cerver release what they replace** (cerver 2.1b-27).
- **1.2b-14 needs 2.1b-27:** the package binds every function when it is imported, so against an older
  `libcerver.so` without the new functions `import cerver` fails with an `AttributeError`.

## 1.2b-13 (from 1.2b-12)

1.2b-13 binds cerver 2.1b-26, HTTP/2 (its list is in the `incompatibilities.md` of cerver, «2.1b-26»). No name of
pycerver changes or goes away, and a service that does not call `http_cerver_set_http2` answers the same bytes:

- **`cerver.http.http2` is new**, and `cerver.http` exports its names: `http_cerver_set_http2`, `Http2Settings`,
  `Http2Stats` and the helpers `http2_settings` and `http2_stats`, and the layers of cerver (the `http2_*` functions
  of the frames, the streams, HPACK, the Huffman code, the fields and the writer of the bridge, with the helpers
  `huffman_encode`, `huffman_decode`, `hpack_encode` and `hpack_decode`). A module that does
  `from cerver.http import *` gets these names too.
- **A cerver with `CERVER_HANDLER_TYPE_EVENTS` that serves HTTP/2 does not start**: `cerver_run` returns an error.
  Neither does a web cerver with TLS whose own ALPN (`tls_settings_set_alpn`) offers `h2` without
  `http_cerver_set_http2`.
- A web cerver with TLS that serves HTTP/2 and has no ALPN of its own offers `h2,http/1.1`, it offered `http/1.1`.
- The handler of a request of HTTP/2 gets it as one of HTTP/1.1, whole in memory up to
  `Http2Settings.max_request_size` (a larger one is a 413), and without its trailers.
- `http_response_stream_end_with_trailers` is new (`cerver.http`): it ends a stream with trailers, after the last
  chunk in HTTP/1.1 and as the header block that ends the stream in HTTP/2.
- `HttpCerver` and `HttpReceive` are larger in C, pycerver does not mirror them. A libcerver older than the 2.1b-26
  fails the import of `cerver`: its symbols of HTTP/2 are missing.

## 1.2b-12 (from 1.2b-11)

1.2b-12 binds cerver 2.1b-25 (its list is in the `incompatibilities.md` of cerver, «2.1b-25»). No exported symbol
changes, and only one name of pycerver:

- **`RequestMethod` is now `HttpRequestMethod`** (`cerver.http`), like the type of C: the type of the method of a
  request, of a route, of an endpoint and of a remote authentication. Its values (`REQUEST_METHOD_GET`, ...) and its
  functions keep their names, so only the code that names the type changes.
- `client_connect_to_cerver` returns 1 when the info of the cerver can not be read, and the connection stays
  registered to the client; `client_request_to_cerver` and `client_request_to_cerver_async` keep the connection in
  the same way when its response can not be read.
- A request with a minor version above 1 (`HTTP/1.2`) is served as HTTP/1.1, it was answered with 400.
- With threads, `http_auth_request` keeps the connection of each thread to the service between its requests.

## 1.2b-11 (from 1.2b-10)

1.2b-11 binds cerver 2.1b-24, the remote authentication (its list is in the `incompatibilities.md` of cerver,
«2.1b-24»). Nothing of 1.2b-10 is removed: it adds `http_auth_request`, `HttpAuthRequest`, `HttpAuthResponse`,
`HttpAuthResponseHandler` and their constants, and it loads only against the 2.1b-24.

- The images of pycerver build cerver with `CURL=1` and carry `libcurl4t64`; without `CURL=1`, `http_auth_request`
  returns 1.
- An authentication handler returns what `http_auth_request` returns: `HTTP_AUTHENTICATION_PENDING` with an event loop,
  and its `on_response` runs later in a thread of the pool; the `HttpAuthResponseHandler` and its data must be kept
  until then.

## 1.2b-10 (from 1.2b-9)

1.2b-10 binds cerver 2.1b-23, TLS in the event loop (its list is in the `incompatibilities.md` of cerver, «2.1b-23»).
No name changes: a cerver with `CERVER_HANDLER_TYPE_EVENTS` takes its TLS (`cerver_set_tls` returns 0, it returned 1
with the 2.1b-22), and the loop runs its handshakes without a thread.

## 1.2b-9 (from 1.2b-8)

1.2b-9 binds cerver 2.1b-22, TLS over threads and in the clients (its list is in the `incompatibilities.md` of
cerver, «2.1b-22»). Nothing of 1.2b-8 is removed: 1.2b-9 adds the package `cerver.tls` and a few names, and it loads
only against the 2.1b-22 (the new functions are not in the 2.1b-21).

**TLS (`cerver.tls`)**

- `tls_settings_create` and its setters (the certificates by SNI, a key in a key store, the versions, the ciphers by
  their IANA names, the groups, ALPN, the authorities, mTLS, the tickets, 0-RTT, OCSP, kTLS, the handshake), that a
  cerver (`cerver_set_tls`) or a client (`client_set_tls`) takes: the settings must not be deleted after they are
  given, also when the call fails.
- `cerver_tls_reload`, `cerver_tls_set_reload_signal`, `cerver_tls_set_reload_watch`, `cerver_tls_get_stats` and
  `client_tls_get_stats` with `TlsStats`.
- A cerver with `CERVER_HANDLER_TYPE_EVENTS` can not have TLS yet: `cerver_set_tls` returns 1.

**HTTP and WebSocket**

- `http_request_get_client_certificate` returns a pointer to a `TlsCertificate` (NULL without one).
- `HTTP_ROUTE_AUTH_TYPE_CERTIFICATE`, `HTTP_CLIENT_CERTIFICATE_*` with `http_group_set_client_certificate` and
  `http_endpoint_set_client_certificate`, `HTTP_STATUS_TOO_EARLY`.
- `http_web_socket_client_set_url` takes `wss://` (it returned 1), with `http_web_socket_client_set_tls` and the new
  `HTTP_WEB_SOCKET_ERROR_TLS`; `http_web_socket_settings_set_loop_callbacks` runs the methods of an endpoint in the
  event loop.

## 1.2b-8 (from 1.2b-7)

1.2b-8 binds cerver 2.1b-21, the WebSocket connections over the event loop (its list is in the `incompatibilities.md`
of cerver, «2.1b-21»). The names follow the ones of C, without aliases; `HttpWebSocketHandlers` and
`HttpWebSocketStats` have new fields, so 1.2b-8 does not load against the 2.1b-20 and 1.2b-7 does not load against
the 2.1b-21 (the functions that it binds were removed or renamed).

**WebSocket**

- **The sends return a `HTTP_WEB_SOCKET_SEND_*`** (they returned 0 when it was sent):
  - QUEUED and BACKPRESSURE were taken; DROPPED, CLOSED and FAILED were not (`http_web_socket_send_result_is_taken`);
  - this is the result of `http_web_socket_send`, `_send_text`, `_send_binary`, `_send_begin`, `_send_write`,
    `_send_end`, `http_web_socket_client_send`, `_send_text`, `_send_binary`, `web_socket_send` and
    `WebSocketReference.send` (`HTTP_WEB_SOCKET_SEND_CLOSED` after `release ()`);
  - a code that checks `not send (...)` reads BACKPRESSURE (1) as a failure.
- **A send never waits:** the queue of the connection takes the message. A message that does not fit is dropped or
  closes with 1008 (`http_web_socket_settings_set_queue`, `http_cerver_set_web_socket_queue`,
  `HTTP_WEB_SOCKET_OVERFLOW_*`), and `on_drain` (`web_socket_handlers (on_drain=...)`) runs when the queue is empty
  again after BACKPRESSURE.
- **With `CERVER_HANDLER_TYPE_EVENTS` a connection has no thread of its own:** its methods run in the threads of the
  pool of its endpoint, one at a time and in order, holding the GIL like before.
- **A connection is registered after its `on_open`:** a broadcast that its `on_open` sends does not reach it (its
  rooms do once it returns), so the example of the chat tells the connection itself with a send.
- **The settings are an object:**
  - `http_endpoint_get_web_socket_settings`, `http_group_get_web_socket_settings` and
    `http_web_socket_client_get_settings` return them for the `http_web_socket_settings_set_*` functions;
  - **removed:** the 8 `http_endpoint_set_web_socket_*` setters, the 8 `http_group_set_web_socket_*` setters, and
    `http_web_socket_client_set_protocols`, `_set_compression`, `_set_compression_options`, `_set_max_message`,
    `_set_ping_milliseconds`, `_set_close_timeout_milliseconds`, `_set_send_timeout_milliseconds` and
    `_set_timeouts_milliseconds` (now `_set_connect_timeout_milliseconds` and `_set_handshake_timeout_milliseconds`);
  - `http_endpoint_set_web_socket` is `http_endpoint_set_web_socket_handlers`, and `http_group_set_web_socket` is
    `http_group_set_web_socket_handlers`;
  - the origin check takes a `HTTP_WEB_SOCKET_ORIGIN_CHECK_*`.
- **The rooms and the broadcasts:**
  - `http_cerver_web_socket_count`, `http_cerver_web_socket_broadcast` and `http_cerver_web_socket_for_each` take a
    `HttpWebSocketTarget` (`web_socket_target (room, endpoint, except_web_socket)`, passed with `byref`, None for
    every connection);
  - **removed:** `http_endpoint_web_socket_broadcast`, `http_cerver_set_web_socket_broadcast_timeout_milliseconds`,
    `HTTP_WEB_SOCKET_DEFAULT_BROADCAST_TIMEOUT`, `HTTP_WEB_SOCKET_MAX_ROOMS` and `HTTP_WEB_SOCKET_ROOM_NAME_SIZE`;
  - `http_web_socket_join` returns a `HTTP_WEB_SOCKET_JOIN_*`;
  - **new:** `http_web_socket_leave_all`, `web_socket_rooms` and `http_cerver_web_socket_get_with_id`;
  - the rooms of a connection are kept during its `on_close`.
- **The close codes are `HTTP_WEB_SOCKET_CLOSE_CODE_*`** (they were `HTTP_WEB_SOCKET_CLOSE_*`), and
  `HTTP_WEB_SOCKET_CLOSE_WITHOUT_CODE` sends a close without a payload.
- **Renamed:** `http_web_socket_get_endpoint_data` is `http_web_socket_get_endpoint_custom_data`, and
  `http_web_socket_client_get_connections` is `http_web_socket_client_get_connections_count`.
- `http_web_socket_client_set_data` takes the method that deletes the data (an empty
  `HttpWebSocketDeleteData ()` for none).
- **New:** `http_web_socket_client_ping`, `http_web_socket_client_get_state`, `http_web_socket_get_buffered_size` and
  `http_web_socket_get_error`.

**HTTP**

- **The names of the enums are `*_to_string`:** `http_status_string`, `http_header_string`, `http_range_type_string`,
  `http_trusted_proxies_string`, `http_stage_string`, `http_abort_reason_string`, `http_client_state_string`,
  `http_parser_lenient_string`, `http_request_method_str` and `http_receive_status_str` are `*_to_string`.
- **New:** `http_request_method_from_string` and `http_cerver_get_parser_lenient`.

## 1.2b-7 (from 1.2b-6)

1.2b-7 binds cerver 2.1b-20 (its list is in the `incompatibilities.md` of cerver, «2.1b-20»). `ClientEventData` has
the new fields `shared_args` and `shared_response` at its end, and `ClientErrorData` the new `shared_args`, so 1.2b-7
reads them with the size of 2.1b-20; 1.2b-6 still reads the fields that it had against 2.1b-20.

- What cerver changes reaches the Python code: a send that times out ends its connection (a peer that does not read
  in all the send timeout); a response without its length says `Connection: close`, the connection was already closed
  after it; `files_create_dir` of a directory that exists returns 0; the arguments and the response of a client event,
  and the arguments of a client error, live until every trigger that still runs is done with them; the JSON rejects a
  NUL byte after a number or a literal; `http_cerver_static_path_add` returns None without memory

## 1.2b-6 (from 1.2b-5)

1.2b-6 binds cerver 2.1b-19, the whole form of keep-alive (its list is in the `incompatibilities.md` of cerver,
«2.1b-19»). 1.2b-6 does not load against the 2.1b-18 (it binds `http_cerver_set_keep_alive_pool_read`).

- What cerver changes reaches the Python code: with `CERVER_HANDLER_TYPE_EVENTS` the threads of the pools read and
  handle the next request of a connection that is kept, without the event loop (the handlers run in those threads as
  before); `http_cerver_set_keep_alive_pool_read (http_cerver, False)` gives back the reads of the 2.1b-18
  (`HTTP_CERVER_DEFAULT_KEEP_ALIVE_POOL_READ` is True)
- `http_request_get_query_params` and `http_request_get_body_values` create their lists the first time that they are
  called (a copy of each pair), and `http_request_query_params_get_value` and `http_request_body_get_value` read the
  pairs without allocating: the values are the same
- The authentication before the body of the next request of a kept connection runs in the thread that reads it, so a
  custom authentication handler runs in a thread of the pool of its route like before, but not always the same one
  as the request before it

## 1.2b-5 (from 1.2b-4)

1.2b-5 binds cerver 2.1b-18, the fixes of the audit of the code that the other lines of cerver made (its list is in
the `incompatibilities.md` of cerver, «2.1b-18»; the same of pycerver 1.1.3 for the 2.0 line). `CerverEventData` and
`CerverErrorEventData` have the new field `shared_args` at their end, so 1.2b-5 reads them with the size of the
2.1b-18; 1.2b-4 still reads the fields that it had against the 2.1b-18, and 1.2b-5 does not load against the 2.1b-17
(it binds `timer_get_gmt_time_r` and `timer_get_local_time_r`).

- What cerver changes reaches the Python code: a setter of the handlers, of the custom data of an endpoint or a group,
  or `connection_set_received_data` releases what it replaces when it is another pointer (keep only the last one); a
  second admin is rejected by default (`admin_cerver_set_max_admins`); `http_response_handle_video` answers 200
  without a Range and 416 after the end of the video; a stream of WebSocket belongs to the thread that began it
- A C program built against cerver 2.1b-18 needs `-D _GNU_SOURCE` (the probe of the tests has it)
- `timer_get_gmt_time` and `timer_get_local_time` are deprecated in cerver: `timer_get_gmt_time_r` and
  `timer_get_local_time_r` write in a struct of the caller
- `lobby_get` and `lobby_search_with_id` are deprecated in cerver, and they never took a reference (the docstring of
  `lobby_get` said they did): `lobby_get_reference` and `lobby_search_with_id_reference` take it, released with
  `lobby_release`

## 1.2b-4 (from 1.2b-3)

1.2b-4 binds cerver 2.1b-17: the named pools of threads of an HTTP cerver, and its health and ready routes. It
does not load against an older cerver (it binds the functions of `cerver/http/core/pool.h`). Nothing changes for a
service that creates no pool and sets none of the routes.

- New, in `cerver.http`: `http_cerver_pool_create ()`, `http_cerver_pool_get_with_name ()`, `http_pool_get_name ()`,
  `http_pool_set_queue_size ()`, `http_pool_set_overload_policy ()`, `http_pool_set_wait_timeout ()`, the helper
  `http_cerver_pool ()` (a pool with its settings), `HTTP_CERVER_POOLS_SIZE`, `HTTP_POOL_DEFAULT_NAME` and
  `HTTP_POOL_NAME_SIZE`; `http_group_set_pool ()`, `http_endpoint_set_pool ()`, `http_route_set_pool ()`, the
  setting `pool=` of the endpoints of an `HttpGroup` and its method `pool ()`
- **Only a cerver with `CERVER_HANDLER_TYPE_EVENTS` starts its named pools:** with threads a warning is logged and
  every request is handled by the thread of its connection, like before
- **A route with a pool that the cerver does not have stops the cerver when it starts** (an error of its routes,
  `http_cerver_routes_error ()`): the pools are created before the routes are compiled
- New: `http_cerver_set_health_route ()`, `http_cerver_set_ready_route ()` and `http_cerver_is_ready ()`. A GET or a
  HEAD of a path that is set as one of them is answered by cerver, before the routes: an endpoint with that path
  and method is not reached. With event loops they are answered also when every thread is busy; the ready route
  answers 503 with `Retry-After` when a pool has no place for a request, without closing the connection
- The metrics have new series: `cerver_http_pool_*` with the label `pool`, `cerver_http_connections*` with event
  loops, and the counters of the health and ready routes
- `tests/e2e/server.py` takes `CERVER_TEST_POOLS=1` (a pool named `slow` with a route in it, and the two routes of
  cerver), `tests/e2e/test_pools.py` starts its own that way

## 1.2b-3 (from 1.2b-2)

1.2b-3 binds cerver 2.1b-16: keep-alive, a connection handles more than one request. It does not load against an
older cerver (it binds the four setters of the 2.1b-16).

- **A cerver with `CERVER_HANDLER_TYPE_EVENTS` keeps its connections by default:** a response only says
  `Connection: close` when its connection is closed after it. A client that reads a response until the server
  closes the connection waits for the time that the connection is kept (128 secs): it has to use the
  `Content-Length` of the response or to send `Connection: close`. A service that wants the behavior of before
  calls `http_cerver_set_keep_alive (http_cerver, False)`. With `CERVER_HANDLER_TYPE_THREADS` nothing changes:
  each connection is closed after its response, unless the service asks to keep them
- **Pipelined requests are answered** with event loops, one at a time and in their order; before, everything after
  the first request of a connection was dropped
- New: `http_cerver_set_keep_alive ()`, `http_cerver_set_keep_alive_timeout ()` and its `_milliseconds`
  (`HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT`, 128 secs, more than the 60 that nginx keeps its upstream connections),
  `http_cerver_set_keep_alive_requests ()` (`HTTP_CERVER_DEFAULT_KEEP_ALIVE_REQUESTS`, 1024, more than the 1000 of
  nginx) and the metric `cerver_http_reused_connections_total`
- The web servers of the e2e tier close each connection after its response (their clients read until the close);
  `CERVER_TEST_KEEP_ALIVE=1` makes one keep them, `tests/e2e/test_keepalive.py` starts its own that way

## 1.2b-2 (from 1.2b-1)

1.2b-2 binds cerver 2.1b-15: the structure of the headers of the 2.1b-14 (every header of cerver changes its path
and the functions with `_by_` are named with `_with_`) and the event loop of the 2.1b-15. 1.2b-2 does not load
against an older cerver (the functions that it binds have the new names), and 1.2b-1 does not load against the
2.1b-14 or newer.

- The bindings with the names of cerver, also in Python: `client_remove_connection_with_sock_fd`,
  `client_get_with_sock_fd`, `client_get_with_session_id`, `files_image_get_type_with_extension`,
  `file_send_with_fd`, `game_type_get_with_name`, `lobby_search_with_id`, `player_comparator_with_id`,
  `player_get_with_sock_fd_list`, `http_content_type_with_mime`, `http_content_type_with_extension`,
  `http_content_type_mime_with_extension`, `http_header_type_with_string`,
  `http_response_header_set_with_name`, `_add_with_name`, `_remove_with_name`, `_count_with_name`,
  `_get_with_name`, `http_response_header_value_with_name` and `http_cerver_add_responses_header_with_name`; the
  names with `_by_` are not in the package anymore
- The C servers and clients of the tests and the probe include the headers with their new paths (the umbrellas
  `cerver/cerver.h` and `cerver/http/http.h`, or the parts that they use)
- New: `CERVER_HANDLER_TYPE_EVENTS`, the event loops of a web cerver, with `cerver_set_io_threads ()`
  (`CERVER_DEFAULT_IO_THREADS`), `cerver_set_max_connections ()` (`CERVER_DEFAULT_MAX_CONNECTIONS`) and
  `cerver_set_overload_wait_timeout ()` (`CERVER_DEFAULT_OVERLOAD_WAIT_TIMEOUT`). It is opt-in:
  `http_cerver_configuration ()` takes `handler_type` and keeps `CERVER_HANDLER_TYPE_THREADS` by default
- With `CERVER_HANDLER_TYPE_EVENTS` the methods that decode the data of a JWT and the uploads generators run in an
  I/O thread of cerver: a Python method there holds the GIL and the thread reads no other connection until it
  returns. The handlers, the middlewares and the custom authentication run in the thpool, like before
- The web servers of the e2e tier take their handler type from `CERVER_TEST_HANDLER` (`threads` by default,
  `events`), that `tests/run.sh` passes to the container

## 1.2b-1 (from 1.1)

1.2b-1 binds the 2.1 line of cerver (`nightly`), the 2.1b-13: the parser is llhttp. It needs a `libcerver.so` of the
2.1b-13 or newer of that line, and it does not load against a cerver of the 2.0 line (the bindings of WebSocket, of
the methods and of the headers of the responses are not in it).

- Without `http_method_str ()` (cerver removed it): `http_request_method_str ()` names every method
- `REQUEST_METHOD_UNDEFINED` is 255 (it was 34) and `REQUEST_METHOD_SIZE` is 47 (it was 29); new
  `REQUEST_METHOD_*` for the 34 methods of HTTP and `QUERY`, all of them can be registered
- `HTTP_ROUTE_METHODS_STRING_SIZE` is 512 (it was 128)
- `http_cerver_set_max_url_size ()` and `http_cerver_set_max_header_size ()` with 0 set the default value
- Only `HTTP/1.0` and `HTTP/1.1` are served: another protocol is a 400 and another version of HTTP a 505, unless
  `HTTP_PARSER_LENIENT_VERSION` is set
- The headers of a response are a list (`http_response_header_set ()`, `_add ()`, `_remove ()`, `_count ()`,
  `_get ()` and the same with `_by_name`): a header can be repeated, like `Set-Cookie`, and it can have any name.
  They arrive in the order they were added, `Connection: close` is added by cerver when the response is sent, and a
  value with a CR, a LF or a NUL is rejected (`http_response_add_header ()` returns 1)
- The WebSocket connections, the clients, the registry and the handshake are opaque: they are only used through
  their functions. The timeouts of WebSocket are set with the `_milliseconds` setters (the old names were removed)
- New: the lenient flags of the parser (`HTTP_PARSER_LENIENT_*`, `http_cerver_set_parser_lenient ()`,
  `http_parser_lenient_string ()`, `http_parser_lenient_description ()`) and
  `http_cerver_add_responses_header_by_name ()`
- New: WebSocket in `cerver.http.websockets`, the endpoints and the groups with `http_group_web_socket_add ()` and
  `web_socket_handlers ()`, the connections, rooms and broadcast, their stats (`http_cerver_web_socket_get_stats ()`,
  `http_web_socket_get_stats ()`), the headers of the upgrade (`http_web_socket_upgrade_add_header ()`), the query
  of a connection (`http_web_socket_get_query ()`) and the client (`http_web_socket_client_*`)
- New: the examples of `websockets/`, `requests/methods.py` and `requests/abandoned.py`

## 1.1.29 (from 1.1.28)

1.1.29 takes the same cervers as 1.1.28. Nothing has to change in a service.

- **A signal always stops a `cerver_start ()` of the main thread.** A SIGINT or a SIGTERM with a handler of
  `signal.signal ()` stops the cerver at once, and its handler is called when `cerver_start ()` returns, as before. With
  clients that connected all the time some signals were lost, and the process went on until it was killed.
- **While `cerver_start ()` runs in the main thread, `signal.getsignal ()` returns another handler** for those two
  signals, the main thread blocks them, and `signal.set_wakeup_fd ()` is taken. All of it is as it was when it returns.
  A process that is forked from another thread in the meantime has the handlers of the application.
- **`cerver_start ()` is a function of Python.** It does not have `argtypes` nor `restype`; the function of ctypes is
  `cerver_start_wait ()`, that does what `cerver_start ()` did.
- **The compiled packages and the image bring cerver 2.0.11,** before it was the 2.0.5. A service that uses them gets its
  changes: when it stops, the clients that do not read their response or that send their request slowly are cut in the end
  of the drain; a response with a status 1xx, 204 or 304 is sent without its body; and a strong `ETag` is sent as a weak one
  when cerver compresses the body. The rest is in the `incompatibilities.md` of cerver, from its 2.0.6.

This did not change, and a service that creates processes has to know it: the threads of cerver block SIGINT and SIGTERM,
and a process that a handler of a request creates, with `subprocess`, `multiprocessing` or `os.fork ()`, starts with both
blocked. `terminate ()` does not stop it, `kill ()` does. The chapter
[Deploy](https://github.com/ermiry-com/py-cerver/blob/1.1.29/guide/06-deploy.md) of the guide of the 1.1.29 has an
executor whose processes stop.

## 1.1.28 (from 1.1.27)

1.1.28 takes the cervers from 2.0.4, like 1.1.27, and says which ones it does not take.

- **It does not take cerver 2.1 or a newer one, or their betas:** `import cerver` raises `CerverLibraryError`, that says
  what to install. No version before it works with cerver 2.1 either, that has other names for functions that they use:
  their error is an undefined symbol, like `http_header_string`. Before you update cerver to 2.1, change to a pycerver of
  the 1.2 line, or stay in a cerver 2.0.

## 1.1.27 (from 1.1.26)

1.1.27 takes the same cervers as 1.1.26, from 2.0.4. Nothing changes for a service: a `cerver_run ()` that gets a
SIGINT or a SIGTERM always stops.

## 1.1.26 (from 1.1.25)

1.1.26 takes the same cervers as 1.1.25, from 2.0.4. Check the first change before the update.

- **An authentication that returns `False` rejects.** With `callback_wrap ()`, an `HttpAuthenticationHandler` or a
  `Delegate` accepts only with the number 0. Check the functions that authenticate in your service: they return 0 to
  accept, and one that returns `False` to accept has to return 0. `True` rejects, as before.
- **While `Worker.delete ()` or `WorkerManager.delete ()` waits for a job, its object does not have its worker or its
  manager anymore.** A job that uses it then gets an error: `push ()` returns 1 and `state ()` returns
  `WORKER_STATE_NONE`. Before, the job that it pushed was accepted, and it could run or be lost.
- **A validator of a param says no when it returns a generator, an iterator or a `Future`,** like when it is async.

## 1.1.23 (from 1.1.22)

- **A schema has its own copy of each `field ()`.** To change the object that `field ()` returned after the class was
  created does not change the schema; the one of the schema is in its `http_fields`.
- **The text of the `TypeError` of a limit that is not of the type of its field is another one,** and it says if the
  limit is of the field or of its items.
- **The examples `auth/custom.py` and `basics/observability.py` do not start with an empty `API_KEY`.** Without the
  variable they still use `example-key`.

- **New:** the `items` of `field ()`, the limits of each item of a list. The limits of a date are checked and are not
  in the OpenAPI document, like the ones of a field that is a date.

## 1.1.20 (from 1.1.19)

- **`cerver_log_traceback ()` writes a control character as a space,** but for the tab and the end of a line, and the
  bytes of a message that are not UTF-8 like `\xf1`. Without an exception it writes only the message, not
  `NoneType: None`.
- **The example `basics/observability.py` answers its metrics in `/api/cerver/metrics`,** with the header `X-Api-Key`
  and in the format of Prometheus, not in `/api/metrics` inside a JSON.

## 1.1.19 (from 1.1.18)

1.1.19 takes the same cervers as 1.1.18, from 2.0.4. Its compiled packages bring cerver 2.0.5 inside.

- **libcerver is looked for in a new order:** the path in `CERVER_LIBRARY`, `/usr/local/lib/libcerver.so`, the name
  `libcerver.so` as the system linker finds it, and at last the library of a compiled package. Before, the third step
  was tried only when `ctypes.util.find_library ()` found a libcerver, in the cache of `ldconfig` or with a compiler
  installed; now the name is always given to the linker.
- **With cerver already installed nothing changes:** a library in `CERVER_LIBRARY` or in `/usr/local/lib` is still the
  one that is used, also with a compiled package, and one that is older than the package needs is still a
  `CerverLibraryError`. The library of the package is used only when there is no other.
- **A library in `LD_LIBRARY_PATH` is always found now,** also in a system where `find_library ()` found none. If it
  is an old one, `import cerver` raises `CerverLibraryError` with the path of its file.
- **With a compiled package, a library that can not be loaded is an error when no other is found before the one of
  the package:** a `CERVER_LIBRARY` that does not exist, or a `/usr/local/lib/libcerver.so` of another architecture,
  raises `CerverLibraryError` and the library of the package does not take its place. A library that is found after
  the one that failed is used, as before. Without a compiled package this does not change.
- **A library that only the system linker finds and that can not be loaded is not an error:** the linker does not say
  if it did not find it or if it could not load it, so the next library is used, also the one of a compiled package.
- **The cerver of the compiled packages is built without `ZLIB=1`:** the responses are not compressed with gzip,
  `http_endpoint_set_compression ()` is accepted and it does nothing, and `http_compression_available ()` returns
  `False`. A service that needs them needs its own cerver.
- **The compiled packages need the OpenSSL 3 of the system** (`libssl.so.3`) and glibc 2.34 or newer. Fedora 45 has a
  newer OpenSSL, and the 3 is in `openssl3-libs`. Alpine has no compiled package.
- **New:** `CERVER_LIBRARY_LINKER_NAME` and `CERVER_LIBRARY_PACKAGED_PATH` in `cerver.lib`.

## 1.1.18 (from 1.1.17)

- **The oldest cerver is now the 2.0.4:** with an older one `import cerver` raises `CerverLibraryError`. The 2.0.5 is
  the recommended one, it is the one of the Dockerfiles, of the workflows and of `cerver-install.sh`.
- **A tool of an MCP server without a schema** tells up to 64 of the arguments that it does not have, with the first 64
  characters of each name.
- **`Settings.load ()` reports a value that is not a text as a problem;** with an environment of your own,
  `setting_str ()` returned it as it was.
- **The default of a `setting_list ()` has the exact type of its items,** so the members of a `StrEnum` or an `IntEnum`
  are still rejected: the environment never makes them.
- **`HttpJson` with `once` raises `TypeError` above a signature:** `@http_signed_request` and `@http_signed_url` go above
  it, so the signature is checked before a response that was kept.
- **`HttpBeforeMiddleware`, `HttpDecodeData` and `SessionIdGenerator` have their own type since the 1.1.17,** they are not
  the `CFUNCTYPE` with the same arguments anymore.
- **Adding a middleware to a group or to a route raises `RuntimeError`** when cerver could not add it.
- **The endpoints of an MCP server have their own `max_body_size`,** 4 bytes for each character of `body_max`: a bigger
  body is answered 413 before the authentication. It replaces the limit of the group and of the cerver, also a smaller
  one; with `max_body_size=None` they have theirs. `body_max` is a whole number, more than zero, whose bytes fit in C.
- **The `Origin` of an MCP server is compared complete:** one with a final `/`, `?` or `#`, or with its scheme in upper
  case, does not enter; no browser sends them.
- **New:** the metrics of the application, the trace context, the log in JSON, `cerver_log_traceback ()`, the
  `Cache-Control` and the compressed copies of the static files, and `cerver_broadcast_to_all_clients ()`.

## 1.1.17 (from 1.1.16)

1.1.17 takes the same cervers as 1.1.16, from 2.0.2, and it is tested with the 2.0.3. What 1.1.16 had
changes in one thing:

- **What decides if a request is let in says no when it fails:** a `before` middleware that raises, or that returns
  something that is not a number or None, answers a 500 and its handler does not run, nor after a middleware that
  already sent a response. With `callback_wrap ()`, so do an `HttpAuthenticationHandler`, an `HttpParamValidate`, a
  `Delegate`, a `FileUploadHandler` and a `ConnectionCustomReceive`, where only a 0 accepts (a validator, any true
  value); an `HttpDecodeData` and a `SessionIdGenerator` that fail give None. The log has the type of the exception.
- **The image of the tests has `redis-server`** and `tests/requirements.txt` has `redis`: the tests of the requests that
  never run twice start their own Redis, and they fail without it. The package does not import `redis`.
- **`HttpResult` has two more attributes,** `fields` and `body`, with what was answered once its response is created.

- **New:** `ServiceClient`, `ServiceBreaker`, `ServiceResponse`, `ServiceError` with `ServiceTimeout`,
  `ServiceUnavailable` and `ServiceResponseTooBig`, `service_deadline`, `HttpIdempotency`, `HttpIdempotencyStore`,
  `HttpIdempotencyMemoryStore`, `HttpIdempotencyRedisStore`, `http_idempotency_fingerprint`, `http_json_response` and
  the `once` argument of `HttpJson`, all in `cerver.http`. They use only the standard library.

## 1.1.16 (from 1.1.15)

1.1.16 takes the same cervers as 1.1.15, from 2.0.2, and nothing that existed changes:

- **New:** `cerver.http.mcp`, with `HttpMcp`, `McpRejection`, `McpToolError` and the functions of the protocol. It is
  not imported by `cerver.http`: a service that does not use it does not load it.
- **An MCP server is only as closed as its authentication:** `HttpMcp.mount ()` does not start without one, answers 401
  when it returns nobody and 503 when it fails, and lets in any other value that it returns.
- **The suite needs the official client of the protocol,** `mcp==2.4.0` in `tests/requirements.txt`: rebuild the image of
  the tests. `tests/run.sh` sets `MCP_CLIENT_REQUIRED=1`, so a run without it fails instead of skipping its tests. The
  client does not have a version for Python 3.10: there its tests are skipped, and the ones of the protocol run.
- **`Settings.load ()` reports a `NAME_FILE` that is not a text as a problem;** with an environment of your own it was a
  `TypeError`.

## 1.1.15 (from 1.1.14)

1.1.15 takes the same cervers as 1.1.14, from 2.0.2, and it is tested with the 2.0.3. Nothing that 1.1.14 had changes
for a service, and these are worth knowing:

- **`http_request_get_body_json ()` returns `None` for a body with thousands of levels,** like for any other body that
  is not a JSON object; before, it raised a `RecursionError` and the request was answered with a 500. The same for
  the data of a token, in `http_request_get_decoded_json ()`.
- **`cerver_teardown ()` is a function of Python** that calls the one of cerver, and before it forgets what the package
  remembers of the cerver. It takes the same argument and returns the same value.
- **An `HttpGroup` remembers its routes** while it lives: the method, the path, the function and the settings of each
  one. `HttpGroup (group)` still works, and it has three more optional arguments.
- **`cerver_broadcast_to_all_clients ()` of cerver 2.0.3 still does not have a binding.**

- **New:** `HttpSchema`, `field`, `http_body`, `http_query`, `http_response`, `http_openapi`, `http_openapi_schema`,
  `SignatureKeys`, `signed_url`, `http_signed_url`, `signed_request_headers` and `http_signed_request`, all in
  `cerver.http`. They use only the standard library. The tests of the document need `openapi-spec-validator`, that is
  in `tests/requirements.txt`.

## 1.1.14 (from 1.1.13)

1.1.14 takes the same cervers as 1.1.13, from 2.0.2, and it is tested with the 2.0.3. Nothing that 1.1.13 had changes.

- **`cerver_broadcast_to_all_clients ()` of cerver 2.0.3 does not have a binding yet,** it will come in another version.

- **New:** `cerver.settings`, with `Settings`, `Secret` and the `setting_*` functions. It uses only the standard
  library, but `import cerver.settings` loads libcerver like the rest of the package.

## 1.1.13 (from 1.1.12)

1.1.13 needs cerver 2.0.2 (its lists are in the `incompatibilities.md` of cerver, from the version that you use to
«2.0.2»): with an older one, `import cerver` raises `CerverLibraryError`.

- **A static path does not serve its hidden files:** a file or a directory that starts with a dot is answered like one
  that does not exist, except `/.well-known`. `http_static_path_set_hidden_files (static_path, True)` serves them.
- **A download that fails after its first bytes is cut:** `http_response_stream_send ()`, `http_response_csv_send ()` and
  `http_response_zip_send ()` end the connection without the end of the body, so the client gets an error and not a body
  that looks complete. The connection of an HTTP/1.0 client is reset, and it can lose bytes that were already sent: a
  proxy like nginx needs `proxy_http_version 1.1`.
- **The headers of `HttpResult`, `HttpError` and the downloads can have any name,** also one without an `HTTP_HEADER_*`;
  before, those were a `ValueError`. `Connection`, `Content-Length`, `Server` and `Transfer-Encoding` are still rejected.
- **`http_multi_part_get_total_wrote ()` stops at 4294967295** for a file of more than 4 GB;
  `http_multi_part_get_saved_size ()` has its size.
- **A files cerver ends the uploads that are too slow:** the default upload handler asks for 1024 bytes per second, besides
  4 receive timeouts. `file_cerver_set_min_receive_rate ()` changes it, but pycerver does not have a function that gets
  the `FileCerver` of a cerver yet.
- **New:** the limiters (`http_cerver_limiter_create ()`), the health listener (`http_cerver_set_health_listener ()`),
  `http_response_stream_abort ()` and `http_response_header_add_with_name ()`.

## 1.1.12 (from 1.1.11)

1.1.12 takes the same cervers as 1.1.11, from 2.0b-89, and it is tested with the 2.0.

- **`http_response_set_data ()` and `http_response_set_header ()` do not take the bytes of Python:** they raise
  `ctypes.ArgumentError`. The response frees that memory, so before, the process ended when it was released. They take
  the address of memory of `malloc ()`; `http_response_set_data_ref ()` takes bytes, and `http_response_create ()`
  copies them. A ctypes pointer is not taken either, only its address (`ctypes.cast (pointer, ctypes.c_void_p)`).
- **New:** `http_json`, `HttpJson`, `HttpResult`, `HttpError` and `HTTP_JSON_RESPONDED`, for the handlers that return
  their data. A handler that sends its own response does not change.
- **New:** `http_response_stream_send ()`, `http_response_csv_send ()`, `http_response_zip_send ()` and
  `http_content_disposition ()`. **A download that fails after its first bytes looks complete to its client:** cerver ends
  the stream. The error is in the log.
- **New:** `http_response_fields ()` and `http_response_fields_add ()`, the headers of a response from a dict.
- **New:** `cerver.testing`, with `HttpTestClient`, and `WorkerHealth` in `cerver.threads`.

## 1.1.11 (from 1.1.10)

1.1.11 binds cerver 2.0b-89 (its lists are in the `incompatibilities.md` of cerver, from «2.0b-85» to «2.0b-89»). pycerver
does not mirror `HttpRequest`, so its new layout does not change the bindings.

- **A route that receives multi-part requests needs the modifier:** set `HTTP_ROUTE_MODIFIER_MULTI_PART` with
  `http_route_set_modifier ()`, also for a form that only has values. cerver answers the others with 415.
- **`http_request_get_n_files ()` and `http_request_get_n_values ()` return an `unsigned int`,** like in cerver.
- **`import cerver` checks the version of the library:** with one that is older than 2.0b-89, or whose version is not
  known, it raises `CerverLibraryError`, an `ImportError` that says which one is needed.
- **`http_request_content_type_is_multi_part ()` compares the type without its parameters,** like cerver: only
  `multipart/form-data`, in any case, is one.
- **New:** `cerver_version_get ()`, the version of the `libcerver.so` that is loaded, and `CERVER_MINIMUM_VERSION`, the
  oldest one that the package takes.

## 1.1.10 (from 1.1.9)

1.1.10 binds cerver 2.0b-84 (its list is in the `incompatibilities.md` of cerver, «2.0b-84»). pycerver does not mirror
`HttpResponse` nor `HttpCerver`, so their new layouts do not change the bindings.

- **A header of a response has the size that it needs,** up to 16 KB for all of them together; before, a value with more
  than 127 or about 240 bytes was not added. A value with a line break is rejected: the function returns 1.
- **New:** `http_response_header_add ()`, that keeps the headers with the same type, for more than one `Set-Cookie`;
  `http_response_add_header ()` replaces them.
- **New:** `http_cerver_set_max_response_headers_size ()` and `HTTP_CERVER_DEFAULT_MAX_RESPONSE_HEADERS_SIZE`.
- **`redirect ()` never sends a redirect without its `Location`:** one that does not fit returns 1 without sending anything, and
  cerver answers the request with 500. A location with a NUL raises `ValueError`; before, it was cut.
- **The docker images install the pycerver of their tree;** they installed the 1.0 of PyPI, that does not work with the
  cerver that they have.
- **1.1.10 needs 2.0b-84:** against an older `libcerver.so`, `import cerver` fails with an `AttributeError`.

## 1.1.9 (from 1.1.8)

1.1.9 binds cerver 2.0b-83 (its list is in the `incompatibilities.md` of cerver, «2.0b-83»).

- **The headers of each part of a multipart have a limit in cerver:** a part whose names and values add more than
  `http_cerver_set_max_header_size ()` (64 KB by default) is answered with 431.
- **New:** the listeners of a cerver, in `cerver.core.listeners`: `listener_add ()`, that returns the id of the new one,
  `cerver_listener_add ()`, `cerver_get_n_listeners ()`, `cerver_listener_get_port ()`,
  `cerver_listener_get_accepted ()`, `connection_get_listener ()` and `CERVER_LISTENER_MAIN`.
- **New:** `http_group_set_listener ()`, and `listener=` in `HttpGroup.create ()`, `HttpGroup.subgroup ()` and
  `http_group ()`: the routes of the group are only served in that listener. **`listener` is not a setting of the
  endpoint of the group:** it goes before `**settings`, and it is applied to the group.
- **New:** `thpool_drain_until ()`, a drain that waits until a deadline of `CLOCK_MONOTONIC`, like the one of
  `socket_deadline_create ()`.
- **1.1.9 needs 2.0b-83:** against an older `libcerver.so`, `import cerver` fails with an `AttributeError`.

## 1.1.8 (from 1.1.7)

1.1.8 binds cerver 2.0b-82 (its list is in the `incompatibilities.md` of cerver, «2.0b-82»). pycerver does not
mirror `MultiPart` (it takes it as a pointer), so its new layout does not change the bindings.

- **The filename and the value of a part are whole:** cerver 2.0b-82 cut them at 255 bytes, and a long `name` or
  `filename` arrived cut; the name of a saved file is shortened to `HTTP_MULTI_PART_SAVED_NAME_MAX_SIZE`, keeping an
  extension of up to `HTTP_MULTI_PART_SAVED_EXTENSION_MAX_SIZE` bytes. The params of the `Content-Disposition` follow
  the `quoted-string`: a value between apostrophes keeps them.
- **New:** `http_multi_part_get_original_filename ()` and `_len ()`, and the key `"client"` of
  `http_multi_part_get_file ()` with the filename as the client sent it (`"original"` is still the sanitized one).
- **New:** `HTTP_CONTENT_TYPE_MOV` and `HTTP_CONTENT_TYPE_MKV`, `http_cerver_set_video_chunk_size ()` and
  `http_response_add_whitelist_cors_header_from_cerver ()`; `http_response_add_whitelist_cors_header ()` and
  `_from_origin ()` are deprecated in cerver.
- **`HTTP_MULTI_PART_FILENAME_SIZE` and `HTTP_MULTI_PART_VALUE_SIZE` are deprecated:** cerver does not use them.
- **1.1.8 needs 2.0b-82:** the package binds every function when it is imported, so against an older
  `libcerver.so` without the new functions `import cerver` fails with an `AttributeError`.

## 1.1.7 (from 1.1.6)

1.1.7 binds cerver 2.0b-81 (its list is in the `incompatibilities.md` of cerver, «2.0b-81»). Only additions: no
mirrored struct changes, so 1.1.6 still works against 2.0b-81 without the new function.

- **New:** `client_request_cerver_stats_with_fields ()`, with the `CERVER_STATS_FIELD_*` bits,
  `CERVER_STATS_FIELD_ALL`, `CERVER_STATS_REQUEST_VERSION` and the `CerverStatsRequest` that the request carries;
  the fields that were not asked for come in 0 in the `CerverStatsSummary`.
- **The setters of the data of cerver release what they replace** (`cerver_set_cerver_data ()` and the ones of the
  players and the lobbies, in cerver 2.0b-81): a Python app that sets the data twice does not release the first one
  itself anymore.
- **1.1.7 needs 2.0b-81:** the package binds every function when it is imported, so against an older
  `libcerver.so` without the new function `import cerver` fails with an `AttributeError`.

## 1.1.6 (from 1.1.5)

1.1.6 binds cerver 2.0b-80 (its list is in the `incompatibilities.md` of cerver, «2.0b-80»). Only additions: no
mirrored struct changes (`Cerver` and `Client` are not mirrored), so 1.1.5 still works against 2.0b-80 without the
new functions.

- **New:** `cerver_set_stats_requests ()` and `client_request_cerver_stats ()`, with `CERVER_PACKET_TYPE_STATS`,
  `CERVER_STATS_SUMMARY_VERSION` and the `CerverStatsSummary` that `CLIENT_EVENT_CERVER_STATS` gets as its response
  data; `cerver_set_receive_resync ()` and `client_set_receive_resync ()`. All are off by default.
- **1.1.6 needs 2.0b-80:** the package binds every function when it is imported, so against an older
  `libcerver.so` without the new functions `import cerver` fails with an `AttributeError`.

## 1.1.5 (from 1.1.4)

1.1.5 binds cerver 2.0b-77 (its list is in the `incompatibilities.md` of cerver, «2.0b-77»). `ClientEventData` has
the new fields `shared_args` and `shared_response` at its end, and `ClientErrorData` the new `shared_args`, so 1.1.5
reads them with the size of 2.0b-77; 1.1.4 still reads the fields that it had against 2.0b-77.

- What cerver changes reaches the Python code: a send that times out ends its connection (a peer that does not read
  in all the send timeout); `files_create_dir` of a directory that exists returns 0; the arguments and the response
  of a client event, and the arguments of a client error, live until every trigger that still runs is done with
  them; the JSON rejects a NUL byte after a number or a literal; `http_cerver_static_path_add` returns None without
  memory

## 1.1.4 (from 1.1.3)

1.1.4 binds cerver 2.0b-76 (its list is in the `incompatibilities.md` of cerver, «2.0b-76»). `Thpool` has the new
field `queue_awaited` at its end, but pycerver only takes a pointer to it, so nothing that it reads changes; 1.1.3
still works against 2.0b-76, and 1.1.4 does not load against 2.0b-75 (it binds `thpool_has_queued`).

- **New:** `thpool_has_queued`, whether a job waits in the queue, without the mutex of the thpool
- What cerver changes reaches the Python code only in its names: the parameters of the JSON functions of cerver have
  full words (pycerver binds them by position)

## 1.1.3 (from 1.1.2)

1.1.3 binds cerver 2.0b-75, the fixes of the audit of its code (its list is in the `incompatibilities.md` of cerver,
«2.0b-75»). `CerverEventData` and `CerverErrorEventData` have the new field `shared_args` at their end, so 1.1.3
reads them with the size of 2.0b-75; 1.1.2 still reads the fields that it had against 2.0b-75, and 1.1.3 does not
load against 2.0b-74 (it binds `timer_get_gmt_time_r` and `timer_get_local_time_r`).

- What cerver changes reaches the Python code: a setter of the handlers, of the custom data of an endpoint or a group,
  or `connection_set_received_data` releases what it replaces when it is another pointer (keep only the last one); a
  second admin is rejected by default (`admin_cerver_set_max_admins`); `http_response_handle_video` answers 200
  without a Range and 416 after the end of the video
- A C program built against cerver 2.0b-75 needs `-D _GNU_SOURCE` (the probe of the tests has it)
- `timer_get_gmt_time` and `timer_get_local_time` are deprecated in cerver: `timer_get_gmt_time_r` and
  `timer_get_local_time_r` write in a struct of the caller
- `lobby_get` and `lobby_search_with_id` are deprecated in cerver, and they never took a reference (the docstring of
  `lobby_get` said they did): `lobby_get_reference` and `lobby_search_with_id_reference` take it, released with
  `lobby_release`

## 1.1.2 (from 1.1.1)

1.1.2 binds cerver 2.0b-74, the structure of the headers of the other lines: every header of cerver changes its path
and the functions with `_by_` are named with `_with_`. 1.1.2 does not load against an older cerver (the functions
that it binds have the new names), and 1.1.1 does not load against 2.0b-74.

- The bindings with the names of cerver, also in Python: `client_remove_connection_with_sock_fd`,
  `client_get_with_sock_fd`, `client_get_with_session_id`, `files_image_get_type_with_extension`,
  `file_send_with_fd`, `game_type_get_with_name`, `lobby_search_with_id`, `player_comparator_with_id`,
  `player_get_with_sock_fd_list`, `http_content_type_with_mime`, `http_content_type_with_extension`,
  `http_content_type_mime_with_extension` and `http_header_type_with_string`; the names with `_by_` are not in the
  package anymore
- The C servers and clients of the tests and the probe include the headers with their new paths (the umbrellas
  `cerver/cerver.h` and `cerver/http/http.h`, or the parts that they use)

## 1.1.1 (from 1.1)

1.1.1 binds cerver 2.0b-73, with the same bindings of 1.1: cerver 2.0b-73 only has fixes, so its API and its
structures are the ones of 2.0b-72, and 1.1 also loads against it. What the fixes of cerver change is what some
calls return with arguments that are not valid (their list is in the `incompatibilities.md` of cerver, «2.0b-73»):
a `None` where cerver crashed now fails or keeps the current value, and the lengths of the truncated values of
HTTP are the ones that were written.

## 1.1 (from 1.0)

1.1 binds cerver 2.0b-72: it needs a `libcerver.so` of that version or newer, and it does not load against an older
one (the bindings of the client state, the stages, the timeouts in milliseconds, the serializer, the histograms, the
system, the game, the settings of the JWTs and the size of the custom headers are not in it). cerver 2.0b-68
recycles the HTTP responses and the buffers of the bodies and 2.0b-69 is the style of the JWT and the JSON: their API
is the one of 2.0b-67, so the bindings did not change with them. cerver 2.0b-70 is the port of the core of cerver
1.8.1, that adds fields to the data of the events and the errors (below). cerver 2.0b-71 and 2.0b-72 are the fixes
of the audit of the HTTP receive (below, in their own section).

- `CerverEventData` and `ClientEventData` have `owns_action_args`, and `CerverErrorEventData` and `ClientErrorData`
  have `delete_action_args` and `owns_action_args` before `error_message`: the `error_message` of an error read with
  a 1.0 structure against cerver 2.0b-70 comes from the wrong bytes
- `cerver_set_sessions (cerver, None)` uses the default session id generator of cerver, 64 hex characters of random
  bytes of the kernel; it returned an error

### Protocol

cerver 2.0b-66 has the protocol of cerver 1.8: a 1.1 client or cerver only talks with a cerver or a client of 2.0b-66
or newer, or of 1.8.

- `PacketHeader` is the header in memory, not the bytes in the wire: the wire has `PACKET_HEADER_SIZE` (32) bytes
  in little endian, written by `packet_header_encode ()` and read by `packet_header_decode ()`
  (`packet_header_to_bytes ()` and `packet_header_from_bytes ()` in Python). Code that sent or read a
  `PacketHeader` with `bytes ()` or `from_buffer_copy ()` breaks
- `PacketHeader.sock_fd` is `route_id` (`c_uint32`), with the generation of the route of a load balancer, its
  `packet_size` is `c_uint64` and it has `flags` (`PACKET_FLAG_SERIALIZED`); `packet_set_header_values ()` takes
  the route id as its last argument
- `Packet` has `lobby`, `encoded_header`, `data_class` and `recycle_next`, so its layout changed
- The objects that cerver sends (the `CerverSummary`, the `ErrorMessage`, the `LobbySummary`) are encoded by their
  schemas, compatible with CBOR: `serializer_schema ()`, `serializer_encode_bytes ()`, `serializer_decode_bytes ()`,
  `packet_create_serialized ()` and `packet_get_object ()`
- `FileHeader.len` is `c_uint64`, and `file_header_get ()` takes the packet and the header

### Names

- `CERVER_DEFAULT_UPDATE_INTERVAL_SECS` is `CERVER_DEFAULT_UPDATE_INTERVAL_SECONDS`
- `CERVER_EVENT_UNKNOWN`, `CERVER_ERROR_UNKNOWN`, `CLIENT_EVENT_UNKNOWN` and `CLIENT_ERROR_UNKNOWN` have new values,
  after the new events and errors of the game
- `ClientEventData` has `owns_response_data` and `CerverEventData` has `lobby`, so their layouts changed

### HTTP

- A static path with authentication (`http_static_path_set_auth ()`) authenticates its requests before their files
  are looked for, and a file that does not exist is answered like a protected one (401 without authentication).
  Before, the authentication of a static path was never applied
- All the sends of a response share one deadline, the send timeout of the cerver or the one of
  `http_cerver_set_send_timeout_milliseconds ()`, so a client that stops reading ends the response at the deadline
  and not after a timeout for each send

### New

- `cerver.games`: the game cerver, the game types, the lobbies with their request objects (`LobbyCreate`,
  `LobbyJoin`, `LobbyRequest`, `LobbySummary`), `lobby_request_send ()`, `lobby_event_on ()`, the players and
  the scoreboards (`game_score_board ()`)
- `cerver.core.serializers` and `cerver.core.systems` (memory, load, cpu, host name and process),
  `cerver.utils.histograms`, `RequestStats` and `HandlerStats` with `cerver_get_request_stats ()` and
  `handler_get_stats ()`
- `cerver_set_auth_schema ()`, `cerver_set_poll_fds ()`, `cerver_set_on_hold_poll_fds ()`,
  `cerver_set_request_handler ()`, `connection_set_auth_object ()`, `connection_set_auth_token ()`,
  `files_copy ()`, `files_remove_recursive ()`, the sends of a socket with a deadline (`socket_send_*_until ()`)
- `http_cerver_set_send_timeout_milliseconds ()`, `http_static_path_set_decode_data ()` and
  `http_static_path_set_authentication_handler ()`

### From 2.0b-70 (the audit of the HTTP receive)

- A response header that does not fit in its slot is rejected: `http_response_add_header ()`,
  `http_response_add_custom_header ()` and `http_cerver_add_responses_header ()` return 1 and the response keeps the
  header that it had; before, the header was sent cut
- The query and the values of a form are split by `&` and `=` before they are decoded: `?key=a%26b` is one value,
  `a&b`. A client that escaped the whole body of a form, with its `=` and `&`, has to escape each value
- The default request timeout is `HTTP_CERVER_DEFAULT_REQUEST_TIMEOUT` (300 secs, it was 0): a request whose body
  takes longer is answered with 408, and `http_cerver_set_request_timeout (http_cerver, 0)` keeps the old behavior
- A custom header fits up to `http_cerver_set_max_custom_header_size ()` (new), by default
  `HTTP_CERVER_DEFAULT_MAX_CUSTOM_HEADER_SIZE` (8192 bytes); it was 512 bytes
- The trailers of a chunked body count for the size and the number of the headers (431), the spaces after the value
  of a header are not part of it, and a target in absolute form is routed by its path
- `Range: bytes=-N` is the range of the last N bytes of the file, with the new `HTTP_RANGE_TYPE_SUFFIX`

### From 2.0b-66 (the security of JWT and JSON)

- `http_cerver_auth_set_jwt_algorithm ()` returns 0 or 1 and does not accept `JWT_ALG_NONE`;
  `http_cerver_auth_configuration ()` does not set an algorithm for `JWT_ALG_NONE`
- The keys are checked when the cerver starts: a secret shorter than its hash, an RSA key of less than 2048 bits or
  an ES key of another curve stops it
- `http_cerver_auth_jwt_add_value_int ()` takes 64 bits; a text value longer than 127 bytes is cut at a complete
  UTF-8 character; `HTTP_JWT_TOKEN_SIZE` is `1 << 14` and `HTTP_JWT_BEARER_SIZE` (new) `1 << 13`
- Tokens are verified strictly with the algorithm of the cerver (canonical base64url, objects without repeated
  keys, the names of RFC 7518, `exp` and `nbf` integers, a maximum size)
- The json responses escape their values and write the reals without `%f` (`1.5`, before `1.500000`)
- New: `http_cerver_auth_set_jwt_max_size ()`, `_require_expiration ()`, `_leeway_seconds ()`, `_issuer ()`,
  `_audience ()`, `HTTP_CERVER_DEFAULT_JWT_MAX_SIZE`

### From 2.0b-65

- `cerver_http_requests_incompleted_total` only counts the requests that cerver could not parse: a client that left is
  in `cerver_http_aborted_requests_total{stage,reason}`, one that a timeout ended in
  `cerver_http_vanished_requests_total{stage}`, and a response that could not be sent in
  `cerver_http_failed_responses_total` (`HTTP_RECEIVE_STATUS_RESPONSE_FAILED`)
- The files of a request that was not completed are always removed, even if `uploads_delete_when_done` is false
- New: `http_receive_get_client_state ()`, `http_receive_is_client_gone ()`, `http_receive_get_stage ()`,
  `http_cerver_set_half_close_is_gone ()`, `http_cerver_set_{headers,request,idle}_timeout_milliseconds ()`, the
  `HTTP_STAGE_*`, `HTTP_ABORT_REASON_*` and `HTTP_CLIENT_STATE_*` constants and their strings

## 1.0 (from 0.9.8)

1.0 binds cerver 2.0b-64: it needs a `libcerver.so` of that version or newer, and it does not load against an older
one (the bindings of the UDP, IPv6, thpool, job queue, worker manager and proxy APIs are not in it).

### Modules

The package is split in subpackages, each one with an explicit `__all__`. The names are the same ones that every
subpackage re-exports, so `from cerver import ...`, `from cerver.http import ...` and `from cerver.threads import ...`
keep working; only the imports of the old modules break:

| 0.9.8 | 1.0 |
|---|---|
| `cerver.cerver` | `cerver.core.cerver`, `cerver.core.policies`, `cerver.core.update`, `cerver.core.run` |
| `cerver.files`, `cerver.handler`, `cerver.timer`, `cerver.packets` | `cerver.core.files`, `cerver.core.handler`, `cerver.core.timer`, `cerver.core.packets` |
| `cerver.network` (a module) | `cerver.network.network` (`cerver.network` is a subpackage) |
| `cerver.http.http` | `cerver.http.cerver.server`, `.routes`, `.uploads`, `.limits`, `.defaults`, `.auth`, `.origins`, `.admin`, `.receive`; `cerver.http.compression`, `cerver.http.proxy` |
| `cerver.http.request` | `cerver.http.requests.methods`, `.getters`, `.params`, `.query`, `.body`, `.multipart`, `.values` |
| `cerver.http.query` | `cerver.http.requests.query` |
| `cerver.http.response` | `cerver.http.responses.core`, `.json`, `.files`, `.stream` |
| `cerver.http.redirect` | `cerver.http.responses.redirects` |
| `cerver.http.route` | `cerver.http.routes` |
| `cerver.http.alg` | `cerver.http.algorithms` |
| `cerver.http.validation` (a module) | `cerver.http.validation.query`, `.body`, `.multipart`, `.image`, `.common` |
| `cerver.threads.job` | `cerver.threads.jobs` |

A `patch ()` of a test must target the module that uses the name now, like `cerver.http.requests.values` or
`cerver.http.validation.query`.

### Names

- The type aliases are in CamelCase: `http_status` is `HttpStatus`, `http_header` is `HttpHeaderType` and
  `jwt_alg_t` is `JwtAlgorithm`
- `http_response_add_custom_header_format` (the variadic C function) is `http_response_add_custom_header_variadic`;
  `http_response_add_custom_header_value ()` is the same
- `PROTOCOL_NONE` was removed, it is not a value of the `Protocol` of cerver
- `handler_delete` was removed, it is a private function of cerver; `worker_remove_reference` was removed, the `Worker`
  class keeps its own callbacks
- The modules no longer leak what they import: `signal`, `json`, `ctypes` and the names of other modules have to be
  imported where they are used

### Behavior

- The library is loaded from `CERVER_LIBRARY`, then from `/usr/local/lib/libcerver.so` and then with
  `ctypes.util.find_library`; when none loads, the import raises `CerverLibraryError` instead of an `OSError`
- Every callback argument of a raw binding is a `c_void_p`: a `CFUNCTYPE` object (like a function decorated with
  `@HttpHandler` or `@ctypes.CFUNCTYPE (...)`) is accepted, a plain Python function raises `ctypes.ArgumentError`
  instead of passing a thunk that is released while cerver still calls it; the helpers (`HttpGroup`, `http_handler`,
  `cerver_event_on`, `client_event_on`, `Worker`, ...) keep the callbacks that they wrap
- `cerver_log_*` pass the message as the argument of a `"%s"` format: a `%` in a message without arguments is written
  as it is (`%%` is written as two), it is no longer read as a printf conversion (a `%n` aborted the process); a
  message with arguments is formatted in Python (`message % arguments`), so `%s` with bytes or str arguments works
  like before. The C functions are `cerver_log_*_variadic`
- `Job` has its `id`, so the offsets of its other fields changed; `HttpOrigin.value` is a `char [256]` and
  `ThreadWork` returns a `void *`, like in C
- `worker_set_delete_data ()` takes a `WorkerDataDelete`, it took a `WorkerMethod`
- `Worker` no longer calls cerver in `__del__`, its worker must be released with `Worker.delete ()`
- `http_jwt_create ()` and `http_jwt_create_and_send ()` raise `TypeError`, before the JWT is created, for a value
  that is not a `str`, an `int` or a `bool` (a `float` used to be dropped in silence); `values` defaults to `None`
- `http_send_response ()` sends a `list` as JSON, like a `dict`
- The validators write `"Field <name> is invalid."` for a value that is present but is not valid (a JSON number of
  `validate_body_int_value_exists ()` / `validate_body_float_value_exists ()` that is of another type); they wrote
  `"Field <name> is required."`
- `validate_query_int_actual_value ()` writes `"Failed to validate field <name>."`, it wrote
  `"Failed to validate field <name> value."`
- `validate_mparts_optional_file_is_image ()` never writes an error, it wrote `"File <name> is not png or jpeg."` for
  a file that is not an image; its `errors` is optional
- `HttpGroup` has `head` and `options`, and `http_group ()` adds the handler of its root

### Packaging

- `setup.py` and `setup.cfg` were replaced by a PEP 621 `pyproject.toml`; Python 3.10 or newer
- The package has a `py.typed`

### Services

The services that are migrated to 1.0 have to change:
- `from cerver.http import http_status` (the error tables of 37 services) to `HttpStatus`
- the imports of the old modules of the table above
- any plain Python function that is passed to a raw binding as a callback, which has to be a `CFUNCTYPE` object
