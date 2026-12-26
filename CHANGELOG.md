## General
- Released pycerver 1.1.13, for cerver 2.0.2 or newer: limits for the clients, a health listener & downloads that say when they are cut
- Using cerver 2.0.2 in the Dockerfiles, the workflows & cerver-install.sh

## HTTP
- Added the limiters, with a rate for each client & a max number of requests at once, for a cerver, a group, an endpoint or a route
- Added http_limiter_key, that tells the clients of a limiter with a function of Python
- Added http_cerver_set_health_listener, that answers /health & /ready in its own port when every thread is busy
- Added http_static_path_set_hidden_files, the static paths of cerver do not serve their hidden files by default
- Added http_response_stream_abort, & using it in the streams, the CSVs & the ZIPs that fail after their first bytes
- Added http_response_header_add_with_name, so the results & the downloads take headers of any name
- Added http_multi_part_get_saved_size, for the files of more than 4 GB

## Files
- Added the binding of file_cerver_set_min_receive_rate, that needs the FileCerver of a cerver, & pycerver does not have its getter yet

## Tests
- Added the e2e tests of the limiters, the health listener, the hidden files, the downloads that are cut & the slow uploads
- Added the example of a service with limits & a health listener
