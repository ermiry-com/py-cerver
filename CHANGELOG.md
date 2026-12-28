## General
- Released pycerver 1.1.28, for the cervers 2.0 from 2.0.4: a cerver 2.1 is rejected with an error that says what to install

## Core
- The import with a cerver 2.1 or a newer one raises CerverLibraryError, before it was an undefined symbol
- Added CERVER_UNSUPPORTED_VERSION, the first line of cerver that pycerver does not take

## Docs
- Fixed the cervers of each version in the table of the README: none of them works with cerver 2.1
- Added the change of the cervers that are taken to the incompatibilities & to the guide

## Tests
- Added the tests of the versions of cerver that are rejected & of the ones of the table
