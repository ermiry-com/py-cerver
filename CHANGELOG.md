## General
- Binding cerver 2.1b-37 in all the Dockerfiles of the images
- Binding cerver 2.1b-37 in the CIs & the script of the install
- Added the Beta 1.2b-23 changes to the incompatibility file

## Bindings
- Reading the count of the parts of requests as unsigned int
- Checking the version of the cerver library when it's loaded
- Fixed the check for the content type of multipart requests
- Documented the modifier that the multipart requests need
- Documented the content types that have their parameters
- Documented when the files and the videos cannot be sent
- Documented the name of an invalid algorithm for the JWTs
- Documented the timeout for the closes of the WebSockets
- Documented the end of the lobbies & of the game cervers
- Documented the owner of connections without their client

## Tests
- Using the multipart modifier in the route with custom auth
- Added the e2e tests for the count of the parts of requests
- Added the tests of the longest query of URLs without path
- Added the e2e tests of multipart requests & content types
