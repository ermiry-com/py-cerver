## General
- Released pycerver 1.2b-36, for cerver 2.1b-41 or newer: the limits of each item of the lists of a schema

## HTTP
- Added the items of field (), the limits of each item of a list, with the place of the item in its error, like tags.3
- The OpenAPI document has the limits & the description of the items of a list
- A schema has its own copy of each field (), so the same one can be used in more than one schema

## Docs
- The guide & the service of the examples limit each tag in their schemas, without a function of their own
- Added what the lists of a schema need to the chapter of the validation of the guide
- Fixed the name of the compiled package in the README

## Packages
- The downloads of the system packages, of cerver & of the tools that build the packages have a limit of time & are tried again
- The jobs of the beta, nightly, production, documentation & release workflows have a limit of time

## Tests
- Added the tests of the limits of the items, in the schemas & in the document
- Added the tests of an upload to a route that does not take it & of a JSON with another Content-Type
