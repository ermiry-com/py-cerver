## General
- Released pycerver 1.2b-32, for cerver 2.1b-41 or newer: the metrics of the application, the trace of a request & the log in JSON
- Using cerver 2.1b-41 in the Dockerfiles, the workflows, the compiled packages & cerver-install.sh

## HTTP
- Added http_metric_counter, http_metric_gauge & http_metric_histogram, the metrics of the application, served with the ones of the cerver
- Added http_metric_add, http_metric_set & http_metric_observe, that change a metric from any thread
- Added http_cerver_set_trace_context & http_request_get_trace_id, the trace id of the traceparent of a request
- Added http_static_path_set_cache_control, the Cache-Control of the files of a static path
- Added http_static_path_set_precompressed, that sends the file.gz that is next to a file to who takes gzip

## Log
- Added cerver_log_set_format, that writes each message of the log as a line of JSON with the id & the trace of its request
- Added cerver_log_traceback, that writes an exception with its traceback as one message of the log
- The exceptions of the methods of a WebSocket & of its on_upgrade go to the log of cerver

## Tests
- Added the e2e tests of the metrics, the trace, the log in JSON & the static files with their compressed copies
- Added the example of the metrics, the trace & the log in JSON of a service
- The examples with an API key end when it is empty
