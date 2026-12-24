## General
- Binding cerver 2.1b-33 in all the Dockerfiles of the images
- Binding cerver 2.1b-33 in the CIs & the script of the install
- Added the Beta 1.2b-20 changes to the incompatibility file

## Bindings
- Added the time between the two GOAWAY of a connection
- Fixed the setters whose memory is freed by the responses
- Bound the setters for the priority of the HTTP/2 responses
- Added the priorities of an endpoint to all of the decorators
- Documented the event loops with the HTTP/2 WebSockets

## Tests
- Probing the constants for the priorities & the two GOAWAY
- Added the e2e tests of the WebSockets in the event loops
- Added the e2e tests for the priorities & the end of HTTP/2
