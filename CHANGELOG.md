## General
- Released pycerver 1.1.11, bound to cerver 2.0b-89: the version of the library is checked when it is loaded
- Raising CerverLibraryError for a libcerver that is older than 2.0b-89, or whose version is not known
- Adding the paths that failed to the error of an old library

## Bindings
- Added cerver_version_get, the version of the libcerver that is loaded, & CERVER_MINIMUM_VERSION
- Reading the values of http_request_get_n_files & http_request_get_n_values as unsigned int
- Comparing the type in http_request_content_type_is_multi_part without its params, like cerver

## Tests
- Added the tests of the versions of the library, of the paths where it is loaded & of its errors
- Added the e2e tests of the count of the files & the values of a request
- Using HTTP_ROUTE_MODIFIER_MULTI_PART in the route with custom auth
- Pinned cerver 2.0b-89 in the Dockerfiles, the workflows & cerver-install.sh
