## General
- Released pycerver 1.5b-1, for cerver 2.4: a cache of the answers of a route, & a 503 for the clients of the handlers that are late

## HTTP
- Added HttpCache & the cache of a route: it keeps the answers of a GET by scope, with event loops, & a route can not have one without its scope
- Added timeout_answer in a route & answer in the timeout of a group: the client gets a 503 when the time ends, & the handler goes on
- Added http_cerver_set_send_pressure_relief (), off by default: the response of a client that does not read ends when a request waits for a thread
- Added the functions of the minimum of the relief & of its count

## Packages
- It needs cerver 2.4, & the compiled packages & the image have it

## Docs
- Added the chapter of the guide about the cache, & an example of boards that are kept by organization
- Added the changes from 1.4b-1 to the incompatibilities

## Tests
- Added the e2e tests of the cache & its scopes, of the late handlers, & of the clients that do not read
