## General
- Released pycerver 1.1.15, for cerver 2.0.2 or newer: schemas of the data of a route with their OpenAPI document, & signed links
- A JSON body with thousands of levels is not valid, also in the data of a token; it was an error of the handler

## HTTP
- Added HttpSchema & field, that declare the body or the query of a route once with the annotations of a class
- Added http_body, http_query & http_response, the decorators of a handler that gets its validated data
- Answering every error of a request together with a 400, by the path of its field & up to 64 of them
- A body is strict: a text is not a number, a bool is not an integer, a null is not a missing field & NaN is not a value
- Converting the texts of a query, with its lists between commas; an empty value is a missing one
- A date is "2026-12-25" & a date with its time "2026-12-25T18:00:00Z", with an optional zone
- Added given (), that tells a null from a missing field, & dump (), the values as what a JSON has
- Added http_openapi, the OpenAPI 3.1 document of the routes of the groups of a cerver; it is off until it is called
- Added http_openapi_schema, the JSON schema of an HttpSchema alone
- A body that rejects the fields that its schema does not have is in the document with its own name, that ends with Strict
- Remembering the routes of each HttpGroup with their function, in HttpGroupRoute; cerver_teardown forgets them
- Added SignatureKeys, with several keys at once: the first one signs & all of them verify
- Added signed_url & http_signed_url, links that end by themselves; one that is not valid is a 403 that does not say why
- Added signed_request_headers & http_signed_request, that sign the method, the path, the query, the time & the body
- Signing the path & the query as they are sent, so only the link exactly as it was made is valid

## Tests
- Added the tests of the schemas, with their document checked by a validator of OpenAPI 3.1
- Added the tests of the signed links & requests against a real cerver
- Added the examples of the schemas & of the signatures
