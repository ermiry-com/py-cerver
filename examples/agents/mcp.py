"""An MCP server in the routes of a service: tools that a model calls over HTTP, each request with who calls.

	TOKEN=secret python3 examples/agents/mcp.py
	curl -i http://localhost:8080/api/mcp -d '{}'                    # 401, with where a client asks for its permission
	curl http://localhost:8080/api/mcp -H 'Authorization: Bearer secret' -H 'MCP-Protocol-Version: 2025-11-25' \
		-d '{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}'
	curl http://localhost:8080/api/mcp -H 'Authorization: Bearer secret' -H 'MCP-Protocol-Version: 2025-11-25' \
		-d '{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "item_find", "arguments": {"query": "la"}}}'
"""

import hmac
import os
import sys
from typing import Literal

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_HEADER_AUTHORIZATION, HTTP_STATUS_UNAUTHORIZED
from cerver.http import HttpGroup, HttpSchema, field
from cerver.http import http_cerver_configuration, http_cerver_get, http_request_get_header_string
from cerver.http.mcp import HttpMcp, McpRejection, McpToolError

SERVICE_NAME = "agents"
SERVICE_PORT = int (os.environ.get ("PORT", 8080))

# a real service checks the token of each person and returns who it is; whoever request_caller () lets in can call every tool
TOKEN = os.environ.get ("TOKEN")

BEARER = "Bearer "

CHALLENGE = {"WWW-Authenticate": "Bearer resource_metadata=\"https://example.com/.well-known/oauth-protected-resource\""}

items = {
	"64b7f0a1c2d3e4f5a6b7c8d9": {"name": "table", "kind": "wood", "owner": "ana"},
	"64b7f0a1c2d3e4f5a6b7c8da": {"name": "lamp", "kind": "metal", "owner": "ana"},
	"64b7f0a1c2d3e4f5a6b7c8db": {"name": "ladder", "kind": "metal", "owner": "luz"}
}

class ItemQuery (HttpSchema):
	query: str | None = field (default=None, max_len=40, description="Words of the name. Without it, every item.")
	kind: Literal ["wood", "metal"] | None = field (default=None, description="Only the items of this kind.")
	limit: int = field (default=10, minimum=1, maximum=50, description="The most items.")

class ItemRead (HttpSchema):
	item: str = field (pattern="[0-9a-f]{24}", description="The id of the item, as item_find returned it.")

class Caller:

	def __init__ (self, name: str):
		self.name = name

def request_caller (request: int):
	"""Returns who calls, or the rejection that says where a client asks for its permission."""
	header = http_request_get_header_string (request, HTTP_HEADER_AUTHORIZATION) or ""

	if ((not header.startswith (BEARER)) or (not hmac.compare_digest (header[len (BEARER):].encode ("utf-8"), TOKEN.encode ("utf-8")))):
		return McpRejection (HTTP_STATUS_UNAUTHORIZED, CHALLENGE)

	return Caller ("ana")

mcp = HttpMcp ("items", version="1.0", title="Items", instructions="Begin with item_find: item_read needs the ids that it returns.")

@mcp.tool ("item_find", ItemQuery, description="Finds the items that the person has.", title="Find items", annotations={"readOnlyHint": True})
def item_find (caller: Caller, values: dict) -> dict:
	found = [
		{"id": key, "name": item["name"]} for key, item in items.items ()
		if ((item["owner"] == caller.name) and ((values["query"] or "") in item["name"]) and (values["kind"] in (None, item["kind"])))
	]

	return {"items": found[:values["limit"]], "cut": len (found) > values["limit"]}

@mcp.tool ("item_read", ItemRead, description="Reads one item.", title="Read an item", annotations={"readOnlyHint": True})
def item_read (caller: Caller, values: dict) -> dict:
	item = items.get (values["item"])

	# the permission is checked over what was read, and one of another person is the same as none
	if ((item is None) or (item["owner"] != caller.name)):
		raise McpToolError ("There is no item with that id. Use item_find to get the ids.")

	return {"name": item["name"], "kind": item["kind"]}

def main () -> int:
	if (not TOKEN):
		print ("TOKEN is missing", file=sys.stderr)

		return 1

	cerver_init ()

	service = http_cerver_configuration (SERVICE_NAME, port=SERVICE_PORT)

	api = HttpGroup.create (http_cerver_get (service), "api")

	mcp.mount (api, "/mcp", authenticate=request_caller)

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
