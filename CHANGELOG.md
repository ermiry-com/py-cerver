## General
- Released pycerver 1.1.18, for cerver 2.0.4 or newer: what cerver 2.0.4 adds for who operates a service
- The Dockerfiles, the workflows & cerver-install.sh use cerver 2.0.5, that is the recommended one

## HTTP
- Added the metrics of the application: http_metric_counter, http_metric_gauge & http_metric_histogram, with their changes
- Added http_cerver_set_trace_context & http_request_get_trace_id_string, the trace id of the traceparent of a request
- Added http_static_path_set_cache_control & http_static_path_set_precompressed, for the static files
- An HttpJson with once below which there is a signature is an error when it is created, with the right order
- An error of cerver when a middleware is added to a group or to a route raises, & a number of another library is a number for what decides
- The log of the key of a limiter that fails has only the type of its exception

## MCP
- The Origin is compared complete, & a body that never fits is not received before the authentication
- A tool without a schema tells the arguments that it does not have with the limits of a schema
- Answering 401 when an authentication returns a coroutine or a generator that already runs in another place

## Settings
- Reporting a variable that is not a text as one more problem, with an environment of your own

## Library
- Added cerver_log_set_format, the log in JSON, & cerver_log_traceback, an exception as one message of the log
- Added cerver_broadcast_to_all_clients

## Tests
- Added the tests of the metrics, the traces & the static files, & of what the log writes in JSON
- Added the example of the metrics, the trace & the log in JSON of a service
