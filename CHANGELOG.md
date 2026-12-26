## General
- Released pycerver 1.1.16, for cerver 2.0.2 or newer: an MCP server in the routes of a service
- Documented how to generate the types & the zod schemas of a client from the OpenAPI document of a service

## HTTP
- Added cerver.http.mcp, with HttpMcp, a server of the Model Context Protocol without sessions or streams
- Speaking the revision 2026-07-28, where each request says its version, & the ones of 2025-11-25 & 2025-06-18
- Added HttpMcp.tool, that makes a tool of a function, with an HttpSchema for its arguments & one for its data
- Rejecting the arguments that a tool does not have, & telling every wrong one in the answer of the tool
- Added HttpMcp.mount, that needs an authentication that returns who calls, or a McpRejection with 401, 403 or 429
- Answering 401 when the authentication returns nobody, & 503 when it fails, without reading the body of the request
- Checking the Origin of a page against the known hosts, & answering 405 to a GET or a DELETE
- Never showing the text of an error of a tool or of the authentication, only its type goes to the log

## Settings
- Reporting the file of a variable that is not a path as one more problem, it was an error of load ()

## Tests
- Added the tests of the MCP server, also with the official client of the protocol in its three modes
- Added the example of an MCP server with two tools & its authentication
- Waiting for the place of a limiter in the test of the health listener, that could get a 503
- Waiting for the handlers of a download before the next test, a HEAD could see the stream of another one
