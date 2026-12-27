## General
- Released pycerver 1.1.19, for cerver 2.0.4 or newer: compiled packages for Linux with their libcerver inside
- Added compiled packages for x86_64 & aarch64, for glibc 2.34 or newer, that do not need cerver to be compiled
- The compiled packages bring cerver 2.0.5, its NOTICE & its licenses, & they use the OpenSSL 3 of the system
- The cerver of the packages is built without zlib: nothing is compressed & http_compression_available is False
- The compiled packages bring the notices of the code inside cerver, the license of modp_b64 & the MPL 2.0 of libjwt
- Checking the certificate of the server in the downloads of cerver of the Dockerfiles & the tests workflow

## Library
- Looking for libcerver by its name with the system linker, that sees LD_LIBRARY_PATH & the copy already loaded
- Looking for the libcerver of the package at last, after CERVER_LIBRARY, /usr/local/lib & the system linker
- The libcerver of the package is not used in the place of a configured or an installed one that failed to load
- Saying where an old libcerver is & how to use the one of the package, & what to install without the OpenSSL 3

## Workflows
- Added the wheels workflow, that builds the packages & checks them in six clean systems in every pull request
- Attaching the packages & their SHA256SUMS to the GitHub Release, in a job after the one that creates it
- The packages are attached only when the tag of the version is of the commit that built them

## Tests
- Added the tests of the order of the libraries, of the hints of the errors & of the cerver of the packages
