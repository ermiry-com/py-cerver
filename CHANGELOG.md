## General
- Binding cerver 2.1b-26 in all the Dockerfiles of the images
- Binding cerver 2.1b-26 in the CIs & the script of the install
- Added the Beta 1.2b-13 changes to the incompatibility file

## Bindings
- Bound the settings & stats of HTTP/2 of the HTTP cervers
- Bound the frames & streams of HTTP/2 with their windows
- Bound the Huffman code & HPACK of HTTP/2 with helpers
- Bound the fields of a request & the writer of the h2 bridge
- Exporting the HTTP/2 package from the one of cerver.http
- Bound the end of a streamed response that has its trailers

## Tests
- Probing the constants & the structs of HTTP/2 of cerver C
- Checking the bindings & the structures of HTTP/2 headers
- Added the unit tests of the HTTP/2 layers without a socket
- Added the integration tests of the HTTP/2 settings & stats
- Added the h2 package of Python to the tests requirements
- Added an e2e test of HTTP/2 by prior knowledge & trailers
- Documented the HTTP/2 tests in the README of the tests
