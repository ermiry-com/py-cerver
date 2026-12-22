## General
- Binding cerver 2.1b-28 in all the Dockerfiles of the images
- Binding cerver 2.1b-28 in the CIs & the script of the install
- Documented the requests client tests in the tests README
- Added the Beta 1.2b-15 changes to the incompatibility file

## Bindings
- Bound the original filenames of the parts & the saved ones
- Bound the parser of the absolute urls & of their authorities
- Bound the check of the h2 request writers of a WebSocket
- Bound the setter for the WebSocket clients to use HTTP/2
- Bound the client for HTTP requests & its helpers in Python

## Tests
- Checking the bindings & the structure of the new headers
- Probing the constants & structures of the new HTTP client
- Added the unit tests of the filenames that the clients send
- Added the unit tests of the parts of urls & of the h2 tunnel
- Added the unit tests of the requests client without a server
- Added the e2e test of a long filename as the client sends it
- Added the e2e tests of the HTTP requests client & its pool
