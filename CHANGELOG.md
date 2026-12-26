## General
- Released pycerver 1.2b-28, for cerver 2.1b-40 or newer: the limits for the clients, the health listener & the downloads that say when they are cut of pycerver 1.1.13
- Using cerver 2.1b-40 in the Dockerfiles, the workflows & cerver-install.sh
- Checking the certificate of the download of cerver in the Dockerfiles & in the tests workflow
- Installing the pycerver of its own tree in the Docker images

## HTTP
- Added the limiters, with a rate for each client & a max number of requests at once, for a cerver, a group, an endpoint or a route
- Added http_limiter_key, that tells the clients of a limiter with a function of Python
- Added http_cerver_set_health_listener, that answers /health & /ready in its own port when every thread is busy
- Added http_static_path_set_hidden_files, the static paths of cerver do not serve their hidden files by default
- Added http_response_stream_abort, & using it in the streams, the CSVs & the ZIPs that fail after their first bytes
- Added http_cerver_set_max_response_headers_size, the most bytes of all the headers of a response
- Added http_multi_part_get_saved_size, for the files of more than 4 GB

## Cerver
- Added cerver_broadcast_to_all_clients, that sends a packet to every client while they connect & leave

## Files
- Added the binding of file_cerver_set_min_receive_rate, that needs the FileCerver of a cerver, & pycerver does not have its getter yet

## Tests
- Added the e2e tests of the limiters, the health listener, the hidden files, the downloads that are cut & the slow uploads
- Added the e2e tests of a limiter & of a stream that is cut over HTTP/2, & of the headers of two cervers in a process
- Added the example of a service with limits & a health listener
- Repeating the signal that stops the servers of tests/legacy, up to three times
