## General
- Released pycerver 1.1.25, for cerver 2.0.4 or newer: the requirements of the guide & of its service install with Python 3.10

## Docs
- Fixed the requirements of the guide with Python 3.10: it uses the last versions of FastAPI & Uvicorn that have it

## Examples
- Fixed the requirements of the service of the guide with Python 3.10: it uses the last version of PyMongo that has it

## Tests
- Added the responses that cerver 2.0.8 sends without a body & its stop with a client that does not read, skipped with an older one
- Fixed the tests of a request that is repeated when its handler already sent the response, but did not end yet

## Workflows
- Added a limit of time to the jobs of the images, the pre-releases, the documentation & the nightly tests
- Trying again the downloads of the system packages & of cerver in the build & the check of a package, when a mirror hangs
