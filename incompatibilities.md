# Incompatibilities

The changes of each version that can break code built with the version before it, the newest first.
Unlike `CHANGELOG.md`, which only has the current version, every entry stays here.

## 1.1.31 (from 1.1.30)

1.1.31 takes the same cervers as 1.1.30.

- **The compiled packages and the image bring cerver 2.0.14,** before it was the 2.0.12. Its other changes are in the
  `incompatibilities.md` of cerver.
- **The header of a part of a multipart/form-data request can have up to 16 params** (the name, the filename and the
  others of its `Content-Disposition`), and so can the `Content-Type` of the request. A request that goes over it in any
  of them is answered with 400 and its handler does not run.

## 1.1.30 (from 1.1.29)

1.1.30 takes the same cervers as 1.1.29.

- **The compiled packages and the image bring cerver 2.0.12,** before it was the 2.0.11, and with it a request has a limit
  of fields: one with more than 4096 in its query, or in its form (a body with the type
  `application/x-www-form-urlencoded`), is answered with 400 and its handler does not run.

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
blocked. `terminate ()` does not stop it, `kill ()` does. The chapter [Deploy](guide/06-deploy.md) of the guide has an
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
