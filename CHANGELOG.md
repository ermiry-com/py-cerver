## General
- Binding cerver 2.1b-25 in all the Dockerfiles of the images
- Binding cerver 2.1b-25 in the CIs & the script of the install
- Added the Beta 1.2b-12 changes to the incompatibility file

## Bindings
- Renamed the RequestMethod alias to HttpRequestMethod
- Documented the failed reads that keep a client connection

## Tests
- Testing that a later minor of HTTP/1.x is served as HTTP/1.1
- Added the e2e test of the remote auth with its own service
