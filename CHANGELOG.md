## General
- Released pycerver 1.2b-30, for cerver 2.1b-40 or newer: the calls to other services & the requests that never run twice of pycerver 1.1.17

## HTTP
- Added ServiceClient, the client of another service, with a time for the whole call: its connection, its retries & its body
- Sending again only what can be repeated: a GET, a HEAD, a PUT & a DELETE; a POST & a PATCH, only with an Idempotency-Key
- Trying again after a failed connection, a 502, a 503 or a 504, with a random wait that grows & respects Retry-After
- Added ServiceBreaker, that answers at once while a service is down, & then lets one call try
- Sending the id & the traceparent of the request that is being answered; the token of the user is given in each call
- Using only the standard library: it does not follow redirections nor read proxies or passwords from the environment
- Added HttpIdempotency & the once argument of HttpJson: a request with the same Idempotency-Key gets the first response
- The key that is kept has who the request is of, its method & its path, so a client never gets the response of another
- Answering a 409 with Retry-After while the first request runs, & a 422 for the same key with another request
- A request that is rejected before its handler, also by a schema or a signature, does not use its key
- A before middleware that raises answers a 500 & its handler does not run, an authentication that raises rejects the request
- A validator of a param or a method that receives a file says no when it raises, & an async on_upgrade answers a 500
- Added HttpIdempotencyMemoryStore, for the tests, & HttpIdempotencyRedisStore, with commands of one key
- Rejecting an async handler that runs once for each Idempotency-Key when it is decorated, or when it returns what has to be awaited
- Telling apart two bodies that are read by pieces with the same key only by their Content-Length
- Added http_json_response, the response of a body that is already encoded
- Added a note to field: its pattern goes to the document as it is, so it uses what Python & JavaScript share

## Tests
- Added the tests of the calls, with services that drip their bytes, cut their bodies & close their connections
- Added the tests of the requests that never run twice with a real Redis, that is now in the image of the tests
- Added the tests of the functions that decide if a request is let in & fail
- Added the examples of the calls & of the requests that never run twice
