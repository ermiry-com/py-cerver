## General
- Released pycerver 1.1.24, for cerver 2.0.4 or newer: two corrections of the guide & a limit of time in the workflows

## Docs
- Fixed the metric of the guide that counts the requests that a limiter answered with 429
- Added to the guide that a multipart body in a route that does not ask for it is answered with 415

## Examples
- The test of the service of the guide looks for the metric of its limiter

## Tests
- Added the answers to a JSON body with another content type & to an upload in a route that does not ask for it

## Workflows
- Added a limit of time to the jobs of the tests, the guide, the packages & the release
- Trying again the install of the headers of OpenSSL in the build of a package, when its mirror does not answer
