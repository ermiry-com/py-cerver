## General
- Released pycerver 1.1.10, bound to cerver 2.0b-84: the headers of a response without a fixed size
- Installing the pycerver of the tree in the Dockerfile, Dockerfile.beta & Dockerfile.test, they installed the 1.0
- Checking out the wiki as a submodule in the docs workflow

## Bindings
- Added http_response_header_add, that keeps the headers with the same type, for more than one Set-Cookie
- Added http_cerver_set_max_response_headers_size & HTTP_CERVER_DEFAULT_MAX_RESPONSE_HEADERS_SIZE
- Returning an error in redirect () when its Location does not fit, without sending the redirect
- Raising ValueError in redirect () for a location with a NUL
- Fixed the docstrings of http_response_set_data & http_response_set_header: the response owns their values and frees them

## Tests
- Added the e2e tests of a long cookie, of two cookies & of a long redirect
- Added the e2e tests of the redirects without a location & of the connections that a listener accepted
- Checking HTTP_CERVER_DEFAULT_MAX_RESPONSE_HEADERS_SIZE in the probe
- Pinned cerver 2.0b-84 in the Dockerfiles, the workflows & cerver-install.sh
