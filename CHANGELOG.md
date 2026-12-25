## General
- Released pycerver 1.1.12, for cerver 2.0b-89 or newer: JSON routes, a test client, downloads by parts & the health of the workers
- Fixed the install of the README, that had the 1.0, with a test that compares it with the version
- Using cerver 2.0 in the Dockerfiles, the workflows & cerver-install.sh

## HTTP
- Added http_json & HttpJson, for the handlers that return their data, with HttpResult & HttpError
- Answering each request of http_json once, with a fixed 500 for any exception & its traceback in the log
- Added http_response_stream_send, http_response_csv_send & http_response_zip_send, that send a body as it is produced
- A download that fails after its first bytes is ended by cerver, so its client gets a body that looks complete
- Added http_response_fields & http_response_fields_add, that check the headers of a response before it is sent
- Added http_content_disposition, with the name of a file in ASCII & in utf-8
- Rejecting the bytes of Python in http_response_set_data & http_response_set_header, they ended the process

## Threads
- Added WorkerHealth, that answers if the loop of a worker moves on to the health check of its container

## Tests
- Added cerver.testing, with an HttpTestClient that runs a real cerver in a free port
- Added the tests of the results, the downloads, the test client & the health, & their examples
