## General
- Added HttpApp to create web services over cerver 3.0 labs
- Added the native extension that takes requests from cerver
- Removed the bindings of cerver 2.x & the helpers of the 1.x
- Requiring the version 3.0b-34 of cerver or any newer one

## HTTP
- Added groups of routes with their auth & their middlewares
- Added the context with the params, the query & the headers
- Added the body of a request as a view without making a copy
- Added text, JSON, bytes & files responses in the context
- Added the content type of a response as any other header
- Added the trusted proxies to have the address of a client
- Added HttpError to end a request with a status & a message
- Handling the requests in Python threads out of event loops
- Raising an error when an ended context is used by a handler
- Answering 503 when the queue is full or a request expires
- Stopping with SIGINT & SIGTERM after the requests end
- Added the send timeout for clients that stop reading
- Answering 401 if an authentication returns None or False
- Refusing the async methods when the routes are created

## Tests
- Added the unit, the integration & the end to end tests
- Added the tests with sanitizers & the ones of the wheel
- Added the tests of failures in handlers, stops & signals

## Documentation
- Added the table to move services from pycerver 1.x to 2.0
- Added an example of an API with authentication & errors
