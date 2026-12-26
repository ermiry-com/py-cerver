## General
- Released pycerver 1.2b-31, for cerver 2.1b-40 or newer: compiled packages for Linux with their libcerver inside
- Added compiled packages for x86_64 & aarch64, for glibc 2.34 or newer, that do not need cerver to be compiled
- The compiled packages bring cerver 2.1b-40, its NOTICE & the licenses of all its code, & they use the OpenSSL 3 of the system
- The cerver of the packages is built without libcurl & zlib: http_auth_request returns 1 & nothing is compressed

## HTTP
- An HttpJson with once below which there is a signature is an error when it is created, with the right order
- An error of cerver when a middleware is added to a group or to a route raises
- The log of the key of a limiter that fails has only the type of its exception

## MCP
- The Origin is compared complete, & a body that never fits is not received before the authentication, also over HTTP/2
- A tool without a schema tells the arguments that it does not have with the limits of a schema
- Answering 401 when an authentication returns a coroutine or a generator that already runs in another place

## Settings
- Reporting a variable that is not a text as one more problem, with an environment of your own

## Library
- Looking for libcerver by its name with the system linker, that sees LD_LIBRARY_PATH & the copy already loaded
- Looking for the libcerver of the package at last, after CERVER_LIBRARY, /usr/local/lib & the system linker
- The libcerver of the package does not take the place of one in CERVER_LIBRARY or in /usr/local/lib that can not be loaded
- Saying where an old libcerver is & how to use the one of the package, & what to install without the OpenSSL 3

## Workflows
- Building the packages with fixed versions of their tools, & stopping if libcerver needs a library that is not of the system
- Added the wheels workflow, that builds the packages & checks them in six clean systems in every pull request
- Attaching the packages & their SHA256SUMS to the GitHub Pre-Release, in a job after the one that creates it, only if its tag is of the same commit

## Tests
- Added the tests of the order of the libraries, of the hints of the errors & of the cerver of the packages
