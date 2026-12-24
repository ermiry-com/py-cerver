## General
- Binding cerver 2.1b-35 in all the Dockerfiles of the images
- Binding cerver 2.1b-35 in the CIs & the script of the install
- Added the Beta 1.2b-22 changes to the incompatibility file

## Bindings
- Changed the default of the web cervers to the event loops
- Added the setter of the unclean close for the HTTP clients
- Documented what an authentication handler has to return
- Documented the methods which can run in the I/O threads
- Documented the files of static paths that have an endpoint
- Documented the events of auth which have no connection

## Tests
- Added the e2e tests of the unclean closes of HTTP clients
- Added the e2e tests for the remote authentication handler
- Running the end to end tests with the event loops in the CI
