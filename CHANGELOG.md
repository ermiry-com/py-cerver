## General
- Binding cerver 2.1b-31 in all the Dockerfiles for the images
- Binding cerver 2.1b-31 in the CIs & the script for the install
- Added the Beta 1.2b-18 changes to the incompatibility file

## Bindings
- Removed the HTTP/2 bridge & the max size of its requests
- Loading libcerver with the errno of the last calls for ctypes
- Bound the methods for the protocol & trailers of a request
- Bound the setters to read the bodies of requests by pieces
- Bound the methods to read a body by its pieces & a helper
- Added the body streaming to all the methods & decorators

## Examples
- Added an example of a cerver that reads a body by pieces

## Tests
- Added the e2e tests for the bodies that are read by pieces
