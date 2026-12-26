"""An MCP server in a real cerver: what goes over HTTP, its statuses, its headers and the bodies that are empty."""

import asyncio
import http.client
import importlib
import json
import os
import pytest
import sys

from cerver import cerver_set_handler_type
from cerver.http import HTTP_HEADER_AUTHORIZATION
from cerver.http import HttpGroup
from cerver.http import HttpSchema
from cerver.http import field
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group_set_body_streaming
from cerver.http import http_group_set_max_body_size
from cerver.http import http_request_get_header_string
from cerver.http.mcp import MCP_VERSION
from cerver.http.mcp import HttpMcp
from cerver.http.mcp import McpRejection
from cerver.testing import HttpTestClient

from handler import handler_type

pytestmark = [pytest.mark.e2e]

PATH = "/api/mcp"

# the same server in a group that reads its bodies by pieces
PIECES_PATH = "/pieces/mcp"

TOKEN = "Bearer good"

CHALLENGE = "Bearer resource_metadata=\"https://example.com/.well-known/oauth-protected-resource\", scope=\"read\""

OFFICIAL_SECONDS = 20

# set where the official client must be, like the CI
OFFICIAL_REQUIRED = "MCP_CLIENT_REQUIRED"

OFFICIAL_MODULES = ("httpx2", "mcp", "mcp.client.streamable_http")

# the first Python that the official client has a version for
OFFICIAL_PYTHON = (3, 11)

META = {"io.modelcontextprotocol/protocolVersion": MCP_VERSION, "io.modelcontextprotocol/clientCapabilities": {}}

# a body that is rejected is small: cerver closes a connection with more bytes than the ones that it drains
FEW_CHARACTERS = 256

class Sum (HttpSchema):
	first: int = field (description="A number.")
	second: int = field (default=0, description="Another number.")

def authenticate (request: int):
	token = http_request_get_header_string (request, HTTP_HEADER_AUTHORIZATION)

	if (token == "Bearer slow"):
		return McpRejection (429, {"Retry-After": "30"})

	if (token == "Bearer broken"):
		return McpRejection (401, {"Not a header": "x"})

	if (token == "Bearer nobody"):
		return None

	return "ana" if (token == TOKEN) else McpRejection (401, {"WWW-Authenticate": CHALLENGE})

def create_service (port: int) -> int:
	service = http_cerver_configuration ("mcp", port=port)
	cerver_set_handler_type (service, handler_type ())

	api = HttpGroup.create (http_cerver_get (service), "api")

	mcp = HttpMcp ("sums", version="1.0")

	@mcp.tool ("sum", Sum, description="Adds two numbers")
	def tool_sum (caller, values: dict) -> dict:
		return {"caller": caller, "sum": values["first"] + values["second"], "text": "ñandú"}

	mcp.mount (api, "/mcp", authenticate=authenticate, origins=["app.example.com"])

	pieces = HttpGroup.create (http_cerver_get (service), "pieces")
	http_group_set_body_streaming (pieces.group, True)

	mcp.mount (pieces, "/mcp", authenticate=authenticate)

	mcp.mount (api, "/small", authenticate=authenticate, max_body_size=128)

	limited = HttpGroup.create (http_cerver_get (service), "limited")
	http_group_set_max_body_size (limited.group, 128)

	mcp.mount (limited, "/group", authenticate=authenticate, max_body_size=None)

	HttpMcp ("few", version="1.0", body_max=FEW_CHARACTERS).mount (api, "/few", authenticate=authenticate)

	return service

@pytest.fixture (scope="module")
def client ():
	with HttpTestClient (create_service) as test_client:
		yield test_client

def modern (client, method: str, params: dict | None = None, headers: dict | None = None):
	params = {**(params or {}), "_meta": META}

	sent = {"Authorization": TOKEN, "MCP-Protocol-Version": MCP_VERSION, "Mcp-Method": method, **({"Mcp-Name": params["name"]} if ("name" in params) else {}), **(headers or {})}

	return client.post (PATH, json={"jsonrpc": "2.0", "id": 7, "method": method, "params": params}, headers=sent)

def test_a_call_of_the_current_revision (client):
	response = modern (client, "tools/call", {"name": "sum", "arguments": {"first": 2, "second": 3}})

	assert (response.status, response.headers["Content-Type"], response.headers["Cache-Control"]) == (200, "application/json", "no-store")
	assert "Mcp-Session-Id" not in response.headers
	assert response.json ()["result"]["structuredContent"] == {"caller": "ana", "sum": 5, "text": "ñandú"}

def test_the_body_is_whole_in_a_group_that_reads_by_pieces (client):
	response = client.post (PIECES_PATH, json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"Authorization": TOKEN, "MCP-Protocol-Version": "2025-11-25"})

	assert (response.status, response.json ()) == (200, {"jsonrpc": "2.0", "id": 1, "result": {}})

@pytest.mark.parametrize ("method", ["GET", "DELETE"])
def test_only_a_post_is_answered_in_a_group_that_reads_by_pieces (client, method: str):
	response = client.request (method, PIECES_PATH, headers={"Authorization": TOKEN})

	assert (response.status, response.headers["Allow"], response.body) == (405, "POST", b"")

def test_a_body_by_pieces_is_not_a_setting_of_it ():
	mcp = HttpMcp ("sums", version="1.0")

	with pytest.raises (ValueError, match="by pieces"):
		mcp.mount (HttpGroup (1), "/mcp", authenticate=authenticate, body_streaming=True)

def test_the_headers_of_the_request_are_read (client):
	response = modern (client, "tools/call", {"name": "sum", "arguments": {"first": 2}}, {"Mcp-Name": "other"})

	assert (response.status, response.json ()["error"]["code"]) == (400, -32020)

def test_the_revisions_of_before (client):
	response = client.post (PATH, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}, headers={"Authorization": TOKEN})

	assert (response.status, response.json ()["result"]["protocolVersion"], "Mcp-Session-Id" in response.headers) == (200, "2025-11-25", False)

	response = client.post (PATH, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers={"Authorization": TOKEN, "MCP-Protocol-Version": "2025-11-25"})

	assert [tool["name"] for tool in response.json ()["result"]["tools"]] == ["sum"]

def test_a_notification_is_accepted_without_a_body (client):
	response = client.post (PATH, json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers={"Authorization": TOKEN, "MCP-Protocol-Version": "2025-11-25"})

	assert (response.status, response.body, response.headers["Content-Length"]) == (202, b"", "0")

def test_without_a_good_token_it_says_where_to_ask (client):
	for headers in (None, {"Authorization": "Bearer bad"}):
		response = client.post (PATH, body="{", headers=headers)

		assert (response.status, response.body, response.headers["WWW-Authenticate"]) == (401, b"", CHALLENGE)

def test_a_body_that_never_fits_is_not_kept_for_the_authentication (client):
	# the limit is of characters, and each one has up to 4 bytes
	assert client.post ("/api/few", body=b"x" * (FEW_CHARACTERS * 4 + 1)).status == 413
	assert client.post ("/api/few", body=b"x" * (FEW_CHARACTERS * 4)).status == 401

def test_a_body_in_chunks_that_never_fits (client):
	connection = http.client.HTTPConnection ("127.0.0.1", client.port, timeout=10)

	try:
		connection.request (
			"POST", "/api/few", body=iter ([b"x" * (FEW_CHARACTERS * 4), b"x"]), encode_chunked=True,
			headers={"Transfer-Encoding": "chunked"}
		)

		assert connection.getresponse ().status == 413

	finally:
		connection.close ()

@pytest.mark.parametrize ("method", ["GET", "DELETE"])
def test_a_method_that_is_not_taken_does_not_keep_a_big_body (client, method: str):
	assert client.request (method, "/api/few", body=b"x" * (FEW_CHARACTERS * 4 + 1)).status == 413
	assert client.request (method, "/api/few", body=b"x" * (FEW_CHARACTERS * 4)).status == 405

@pytest.mark.parametrize ("path", ["/api/small", "/limited/group"])
def test_the_limit_of_the_body_can_be_another_or_the_one_of_its_group (client, path):
	assert client.post (path, body=b"x" * 129).status == 413
	assert client.post (path, body=b"x" * 128).status == 401

def test_too_many_requests (client):
	response = client.post (PATH, body="{", headers={"Authorization": "Bearer slow"})

	assert (response.status, response.body, response.headers["Retry-After"]) == (429, b"", "30")

@pytest.mark.parametrize ("origin, status", [("https://app.example.com", 200), ("https://other.example.com", 403)])
def test_the_origin_of_a_page (client, origin: str, status: int):
	response = client.post (PATH, json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"Authorization": TOKEN, "MCP-Protocol-Version": "2025-11-25", "Origin": origin})

	assert response.status == status

@pytest.mark.parametrize ("method", ["GET", "DELETE"])
def test_there_are_no_streams_nor_sessions (client, method: str):
	response = client.request (method, PATH, headers={"Authorization": TOKEN})

	assert (response.status, response.headers["Allow"], response.body) == (405, "POST", b"")

def test_a_body_that_is_not_json (client):
	response = client.post (PATH, body="{", headers={"Authorization": TOKEN})

	assert (response.status, response.json ()["error"]["code"]) == (400, -32700)

def test_an_authentication_that_returns_nobody_does_not_enter (client):
	response = client.post (PATH, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers={"Authorization": "Bearer nobody", "MCP-Protocol-Version": "2025-11-25"})

	assert (response.status, response.body) == (401, b"")

def test_a_rejection_that_can_not_be_sent_is_still_answered (client):
	response = client.post (PATH, body="{", headers={"Authorization": "Bearer broken"})

	assert (response.status, response.body) == (500, b"")

def test_a_text_that_utf8_does_not_have_is_answered (client):
	response = client.post (PATH, body="{\"jsonrpc\": \"2.0\", \"id\": \"\\ud800\", \"method\": \"ping\"}", headers={"Authorization": TOKEN, "MCP-Protocol-Version": "2025-11-25"})

	assert (response.status, response.body) == (200, b"{\"jsonrpc\": \"2.0\", \"id\": \"\\ud800\", \"result\": {}}")

def test_an_id_that_json_does_not_have_is_answered (client):
	response = client.post (PATH, body="{\"jsonrpc\": \"2.0\", \"id\": NaN, \"method\": \"ping\"}", headers={"Authorization": TOKEN, "MCP-Protocol-Version": "2025-11-25"})

	assert (response.status, response.json ()["error"]["code"]) == (400, -32600)

def official_required () -> tuple:
	"""The modules of the official client of the protocol, that is only in the image of the tests; without it the test is skipped."""
	return tuple (pytest.importorskip (name) for name in OFFICIAL_MODULES)

def official (client, mode: str, work, token: str = TOKEN):
	"""Something done with the official client of the protocol."""
	httpx2, mcp, mcp_http = official_required ()

	async def run ():
		async with httpx2.AsyncClient (timeout=OFFICIAL_SECONDS, headers={"Authorization": token}) as http:
			async with mcp.Client (mcp_http.streamable_http_client (f"http://127.0.0.1:{client.port}{PATH}", http_client=http), mode=mode) as session:
				return await work (session)

	return asyncio.run (run ())

class TestOfficialClient:

	@pytest.mark.parametrize ("mode", ["auto", MCP_VERSION, "legacy"])
	def test_it_lists_and_calls_with_each_protocol (self, client, mode: str):
		async def work (session):
			tools = (await session.list_tools ()).tools
			result = await session.call_tool ("sum", {"first": 2, "second": 3})

			return tools, result

		tools, result = official (client, mode, work)

		assert [(tool.name, tool.description) for tool in tools] == [("sum", "Adds two numbers")]
		assert tools[0].input_schema["required"] == ["first"]

		assert (result.is_error, result.structured_content) == (False, {"caller": "ana", "sum": 5, "text": "ñandú"})

	@pytest.mark.parametrize ("mode", ["auto", "legacy"])
	def test_an_argument_that_is_wrong_is_an_answer_that_it_reads (self, client, mode: str):
		async def work (session):
			return await session.call_tool ("sum", {"first": 2, "other": 1})

		result = official (client, mode, work)

		assert (result.is_error, result.content[0].text) == (True, "other: Field other is unknown.")

	def test_without_a_good_token_it_does_not_enter (self, client):
		async def work (session):
			return await session.list_tools ()

		# before the block: a skip is a BaseException too
		official_required ()

		with pytest.raises (BaseException) as raised:
			official (client, "auto", work, token="Bearer bad")

		errors = [raised.value]
		while (errors and isinstance (errors[0], BaseExceptionGroup)):
			errors = [*errors[0].exceptions, *errors[1:]]

		# what the official client raises for a response that is not of the protocol, like a 401 without a body
		assert [(type (error).__name__, getattr (error, "code", None)) for error in errors] == [("MCPError", -32603)], repr (errors)

	def test_it_is_in_the_image (self):
		"""Without the official client the tests of this class are skipped, and a run without them is not a green one."""
		if ((os.environ.get (OFFICIAL_REQUIRED)) and (sys.version_info >= OFFICIAL_PYTHON)):
			for name in OFFICIAL_MODULES:
				assert importlib.import_module (name) is not None

@pytest.mark.parametrize ("origins", [
	["https://app.example.com", "https://other.example.com"], ["https://other.example.com", "https://app.example.com"],
	["https://app.example.com", "https://app.example.com"], ["https://app.example.com/", "https://other.example.com"], [b"https://\xff.example.com"]
])
def test_a_request_with_two_origins_or_one_that_is_not_text_does_not_enter (client, origins: list):
	"""A browser sends one: with two, none of them is chosen, and one that can not be read is not a missing one."""
	body = json.dumps ({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode ("utf-8")

	connection = http.client.HTTPConnection ("127.0.0.1", client.port, timeout=OFFICIAL_SECONDS)

	try:
		connection.putrequest ("POST", PATH)

		for name, value in (("Authorization", TOKEN), ("MCP-Protocol-Version", "2025-11-25"), ("Content-Type", "application/json"), ("Content-Length", str (len (body)))):
			connection.putheader (name, value)

		for origin in origins:
			connection.putheader ("Origin", origin)

		connection.endheaders (body)

		response = connection.getresponse ()
		response.read ()

		assert response.status == 403

	finally:
		connection.close ()
