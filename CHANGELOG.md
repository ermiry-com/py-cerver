## General
- Released pycerver 1.2b-29, for cerver 2.1b-40 or newer: the MCP server in the routes of a service of pycerver 1.1.16
- Documented how to generate the types & the zod schemas of a client from the OpenAPI document of a service

## HTTP
- Added cerver.http.mcp, with HttpMcp, a server of the Model Context Protocol without sessions or streams
- Speaking the revision 2026-07-28, where each request says its version, & the ones of 2025-11-25 & 2025-06-18
- Added HttpMcp.tool, that makes a tool of a function, with an HttpSchema for its arguments & one for its data
- Rejecting the arguments that a tool does not have, & telling every wrong one in the answer of the tool
- Added HttpMcp.mount, that needs an authentication that returns who calls, or a McpRejection with 401, 403 or 429
- Answering 401 when the authentication returns nobody, & 503 when it fails, before the body of the request is read as JSON
- Checking the Origin of a page against the known hosts, & answering 405 to a GET or a DELETE
- Reading the body of an MCP request whole, also in a group that reads its bodies by pieces
- Never showing the text of an error of a tool or of the authentication, only its type goes to the log

## Settings
- Reporting the file of a variable that is not a path as one more problem, it was an error of load ()

## Tests
- Added the tests of the MCP server, also over HTTP/2 & with the official client of the protocol in its three modes
- Added the example of an MCP server with two tools & its authentication
