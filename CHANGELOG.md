## General
- Added the JSON routes, the test client, the downloads by parts & the health of the workers of pycerver 1.1.12
- Fixed the install of the README, that had the 1.0, with a test that compares it with the version
- Checking out the wiki as a submodule in the docs workflow

## HTTP
- Added http_json & HttpJson, for the handlers that return their data, with HttpResult & HttpError
- Answering each request of http_json once, with a fixed 500 for any exception & its traceback in the log
- Added http_response_stream_send, http_response_csv_send & http_response_zip_send, that send a body as it is produced
- A download that fails after its first bytes is ended by cerver, so its client gets a body that looks complete
- Leaving to cerver the errors of the bodies by pieces of an http_json handler, that are a 413, a 408 or a 400
- Added http_response_fields, http_response_fields_have & http_response_fields_add, that check the headers of a response before it is sent
- Added http_content_disposition, with the name of a file in ASCII & in utf-8

## Threads
- Added WorkerHealth, that answers if the loop of a worker moves on to the health check of its container

## Tests
- Added cerver.testing, with an HttpTestClient that runs a real cerver in a free port
- Added the tests of the results, the downloads, the test client & the health, & their examples
- Added the e2e tests of the bodies by pieces that do not arrive whole, of the scheme & of a listener without TLS
- Added the e2e tests of http_json, a CSV & a handler that waits for its client, over HTTP/2
