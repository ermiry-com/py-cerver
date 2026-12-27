## General
- Released pycerver 1.1.23, for cerver 2.0.4 or newer: the limits of each item of a list in a schema

## Library
- Added items to field: the limits of each item of a list, with another field, also in a list of lists & in a query
- The error of an item has its place, like tags.3, & its limits are in the OpenAPI document & in the tools of MCP
- The same field can be in two schemas: each one has its own name & its own type

## Docs
- Added where the admin routes are in a service with http_openapi, & how to add its document to a group with HttpOpenApi

## Examples
- The example of the schemas limits each one of its tags
- The examples of the custom authentication & of observability do not start with an empty key
- The example of the custom authentication compares its key as bytes, like the one of observability
- The guide & its service limit each tag of a note with the items of field, not with a function of their own

## Tests
- Added the tests of the limits of the items & of a field that two schemas share
- Added the tests of the admin routes with a document, & of a document with the authentication of its group
- Added the tests of the examples with an empty key
