"""Unit tests for cerver.http.mcp: the protocol of each revision, the tools and who can call, without a cerver."""

import base64
import gc
import json
import pytest
import sys
import time
from pathlib import Path

from cerver.http import HTTP_SCHEMA_MAX_ERRORS
from cerver.http import HTTP_SCHEMA_NAME_SIZE
from cerver.http import HttpSchema
from cerver.http import field
from cerver.http.mcp import MCP_VERSION
from cerver.http.mcp import HttpMcp
from cerver.http.mcp import McpFailure
from cerver.http.mcp import McpRejection
from cerver.http.mcp import McpResponse
from cerver.http.mcp import McpToolError
from cerver.http.mcp import mcp_encode
from cerver.http.mcp import server as server_module

pytestmark = [pytest.mark.unit]

BEFORE = "2025-11-25"
OLDEST = "2025-06-18"

META = {"io.modelcontextprotocol/protocolVersion": MCP_VERSION, "io.modelcontextprotocol/clientCapabilities": {}}

SERVER = {"name": "items", "title": "The items", "version": "1.0"}

SECRET = "hunter2-Zq9"

class ItemQuery (HttpSchema):
	"""What finds the items."""

	query: str | None = field (default=None, max_len=20, description="Words of the name.")
	item: str | None = field (default=None, pattern="[0-9a-f]{24}", description="The id of one item.")
	limit: int = field (default=5, minimum=1, maximum=10, description="The most items.")

class Items (HttpSchema):
	items: list [str]
	limit: int

class Caller:

	def __init__ (self, name: str):
		self.name = name

def create () -> HttpMcp:
	mcp = HttpMcp ("items", version="1.0", title="The items", instructions="Begin with item_find.")

	@mcp.tool ("item_find", ItemQuery, description="Finds the items", title="Find items", output=Items, annotations={"readOnlyHint": True})
	def item_find (caller, values: dict) -> dict:
		return {"items": [f"{caller.name}:{values['query']}"], "limit": values["limit"]}

	@mcp.tool ("clock")
	def clock (caller, values: dict, deadline: float) -> dict:
		"""Says how many seconds it has."""
		return {"seconds": round (deadline - time.monotonic ())}

	@mcp.tool ("refuse")
	def refuse (caller, values: dict):
		raise McpToolError ("Ask for less.")

	@mcp.tool ("broken")
	def broken (caller, values: dict):
		raise RuntimeError (SECRET)

	@mcp.tool ("slow", timeout=1)
	def slow (caller, values: dict):
		raise TimeoutError (SECRET)

	@mcp.tool ("words")
	def words (caller, values: dict):
		return ["a", "b"]

	return mcp

@pytest.fixture
def mcp () -> HttpMcp:
	return create ()

def post (mcp: HttpMcp, body, headers: dict | None = None, authenticate=None, origins=()):
	lowered = {name.lower (): value for name, value in (headers or {}).items ()}

	return mcp.post (
		body if ((isinstance (body, str)) or (body is None)) else json.dumps (body), lambda name: lowered.get (name.lower ()),
		authenticate or (lambda: Caller ("ana")), origins
	)

def modern (mcp: HttpMcp, method: str, params: dict | None = None, headers: dict | None = None, meta: dict | None = None, **options):
	params = {**(params or {}), "_meta": META if (meta is None) else meta}

	sent = {"MCP-Protocol-Version": MCP_VERSION, "Mcp-Method": method, **({"Mcp-Name": params["name"]} if ("name" in params) else {}), **(headers or {})}

	return post (mcp, {"jsonrpc": "2.0", "id": 7, "method": method, "params": params}, {name: value for name, value in sent.items () if (value is not None)}, **options)

def before (mcp: HttpMcp, method: str, params: dict | None = None, version: str | None = BEFORE, **options):
	return post (mcp, {"jsonrpc": "2.0", "id": 3, "method": method, "params": params or {}}, {"MCP-Protocol-Version": version} if (version) else None, **options)

class TestCurrentRevision:

	def test_what_it_says_of_itself (self, mcp):
		answer = modern (mcp, "server/discover")

		assert (answer.status, answer.headers, answer.data["id"], answer.data["jsonrpc"]) == (200, None, 7, "2.0")
		assert answer.data["result"] == {
			"resultType": "complete", "supportedVersions": [MCP_VERSION], "capabilities": {"tools": {}}, "ttlMs": 3600000, "cacheScope": "public",
			"instructions": "Begin with item_find.", "_meta": {"io.modelcontextprotocol/serverInfo": SERVER}
		}

	def test_the_tools (self, mcp):
		result = modern (mcp, "tools/list").data["result"]

		assert (result["resultType"], result["cacheScope"], result["ttlMs"]) == ("complete", "public", 3600000)
		assert result["_meta"] == {"io.modelcontextprotocol/serverInfo": SERVER}
		assert [tool["name"] for tool in result["tools"]] == ["item_find", "clock", "refuse", "broken", "slow", "words"]

		tool = result["tools"][0]

		assert (tool["title"], tool["description"], tool["annotations"]) == ("Find items", "Finds the items", {"readOnlyHint": True})
		assert tool["inputSchema"]["additionalProperties"] is False
		assert tool["inputSchema"]["properties"]["limit"] == {"type": "integer", "minimum": 1, "maximum": 10, "default": 5, "description": "The most items."}
		assert "[0-9a-f]{24}" in json.dumps (tool["inputSchema"]["properties"]["item"])
		assert tool["outputSchema"]["required"] == ["items", "limit"]

		assert result["tools"][1] == {"name": "clock", "description": "Says how many seconds it has.", "inputSchema": {"type": "object", "additionalProperties": False}}

	def test_a_call (self, mcp):
		answer = modern (mcp, "tools/call", {"name": "item_find", "arguments": {"query": "chair"}})
		result = answer.data["result"]

		assert (answer.status, result["resultType"], result["isError"]) == (200, "complete", False)
		assert result["structuredContent"] == {"items": ["ana:chair"], "limit": 5}
		assert json.loads (result["content"][0]["text"]) == result["structuredContent"]

	@pytest.mark.parametrize ("headers", [
		{"MCP-Protocol-Version": None}, {"MCP-Protocol-Version": BEFORE}, {"Mcp-Method": None}, {"Mcp-Method": "tools/list"}, {"Mcp-Name": None},
		{"Mcp-Name": "clock"}, {"Mcp-Name": "=?base64?%%?="}
	])
	def test_the_headers_say_the_same_as_the_body (self, mcp, headers: dict):
		answer = modern (mcp, "tools/call", {"name": "item_find", "arguments": {}}, headers)

		assert (answer.status, answer.data["error"]["code"], answer.data["id"]) == (400, -32020, 7)

	def test_a_name_in_base64 (self, mcp):
		encoded = base64.b64encode (b"item_find").decode ()

		assert modern (mcp, "tools/call", {"name": "item_find", "arguments": {}}, {"Mcp-Name": f"=?base64?{encoded}?="}).status == 200

	def test_a_version_that_is_not_spoken (self, mcp):
		answer = modern (mcp, "tools/list", headers={"MCP-Protocol-Version": "2030-01-01"}, meta={**META, "io.modelcontextprotocol/protocolVersion": "2030-01-01"})

		assert (answer.status, answer.data["error"]["code"]) == (400, -32022)
		assert answer.data["error"]["data"] == {"supported": [MCP_VERSION, BEFORE, OLDEST], "requested": "2030-01-01"}

	def test_without_what_each_request_must_say (self, mcp):
		answer = modern (mcp, "tools/list", meta={"io.modelcontextprotocol/protocolVersion": MCP_VERSION})

		assert (answer.status, answer.data["error"]["code"]) == (400, -32602)

	@pytest.mark.parametrize ("method", ["resources/list", "prompts/list", "initialize", "ping", "subscriptions/listen"])
	def test_what_it_does_not_have (self, mcp, method: str):
		answer = modern (mcp, method)

		assert (answer.status, answer.data["error"]["code"], answer.data["id"]) == (404, -32601, 7)

	def test_a_tool_that_does_not_exist (self, mcp):
		answer = modern (mcp, "tools/call", {"name": "none", "arguments": {}})

		assert (answer.status, answer.data["error"]["code"]) == (400, -32602)

	def test_data_that_is_not_an_object (self, mcp):
		assert modern (mcp, "tools/call", {"name": "words"}).data["result"]["content"][0]["text"] == "[\"a\", \"b\"]"

class TestRevisionsBefore:

	@pytest.mark.parametrize ("asked, answered", [(BEFORE, BEFORE), (OLDEST, OLDEST), ("2025-03-26", BEFORE), ("2030-01-01", BEFORE), (None, BEFORE)])
	def test_it_says_hello_without_a_session (self, mcp, asked, answered: str):
		answer = before (mcp, "initialize", {"protocolVersion": asked, "capabilities": {}, "clientInfo": {"name": "x", "version": "1"}}, version=None)

		assert (answer.status, answer.headers) == (200, None)
		assert answer.data["result"] == {"protocolVersion": answered, "capabilities": {"tools": {}}, "serverInfo": SERVER, "instructions": "Begin with item_find."}

	@pytest.mark.parametrize ("version", [BEFORE, OLDEST])
	def test_it_lists_and_calls (self, mcp, version: str):
		tools = before (mcp, "tools/list", version=version).data["result"]

		assert list (tools) == ["tools"]

		result = before (mcp, "tools/call", {"name": "item_find", "arguments": {"limit": 2}}, version=version).data["result"]

		assert (result["isError"], result["structuredContent"]) == (False, {"items": ["ana:None"], "limit": 2})
		assert "resultType" not in result

	def test_a_ping (self, mcp):
		assert before (mcp, "ping").data == {"jsonrpc": "2.0", "id": 3, "result": {}}

	def test_a_request_without_its_version_is_rejected (self, mcp):
		answer = before (mcp, "tools/list", version=None)

		assert (answer.status, answer.data["error"]["code"]) == (400, -32020)

	@pytest.mark.parametrize ("version", ["2025-03-26", "2024-11-05", "x"])
	def test_a_version_that_is_not_spoken (self, mcp, version: str):
		answer = before (mcp, "tools/list", version=version)

		assert (answer.status, answer.data["error"]["code"], answer.data["error"]["data"]["requested"]) == (400, -32022, version)

	def test_what_it_does_not_have_is_an_error_with_200 (self, mcp):
		answer = before (mcp, "resources/list")

		assert (answer.status, answer.data["error"]["code"]) == (200, -32601)

		answer = before (mcp, "tools/call", {"name": "none"})

		assert (answer.status, answer.data["error"]["code"]) == (200, -32602)

	def test_data_that_is_not_an_object_goes_only_as_text (self, mcp):
		result = before (mcp, "tools/call", {"name": "words"}).data["result"]

		assert ("structuredContent" in result, result["content"][0]["text"]) == (False, "[\"a\", \"b\"]")

	def test_a_notification_has_no_answer (self, mcp):
		answer = post (mcp, {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"MCP-Protocol-Version": BEFORE})

		assert (answer.status, answer.data) == (202, None)

class TestMessages:

	@pytest.mark.parametrize ("body, code", [
		("{", -32700), ("", -32700), (None, -32700), ("[]", -32600), ("null", -32600), ({"jsonrpc": "1.0", "id": 1, "method": "ping"}, -32600),
		({"jsonrpc": "2.0", "id": 1}, -32600), ([{"jsonrpc": "2.0", "id": 1, "method": "ping"}], -32600), ("[" * 20000, -32700),
		({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": [1]}, -32602), ("\"" + "x" * 70000 + "\"", -32600),
		({"jsonrpc": "2.0", "id": {"a": 1}, "method": "ping"}, -32600), ({"jsonrpc": "2.0", "id": True, "method": "ping"}, -32600),
		("NaN", -32600)
	])
	def test_what_is_not_a_request (self, mcp, body, code: int):
		answer = post (mcp, body, {"MCP-Protocol-Version": BEFORE})

		# only the one whose body is a request has its id
		assert (answer.status, answer.data["error"]["code"], answer.data["id"]) == (400, code, 1 if (code == -32602) else None)

	def test_the_most_characters_of_a_body (self):
		mcp = HttpMcp ("items", "1.0", body_max=100)

		assert post (mcp, {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"x": "y" * 100}}, {"MCP-Protocol-Version": BEFORE}).data["error"]["code"] == -32600

class TestArguments:

	@pytest.mark.parametrize ("arguments, name", [
		({"other": 1}, "other"), ({"limit": 11}, "limit"), ({"limit": "5"}, "limit"), ({"limit": True}, "limit"), ({"query": "x" * 21}, "query"),
		({"item": "xyz"}, "item"), ([1], "arguments"), ("x", "arguments")
	])
	def test_one_that_is_wrong_is_an_answer_with_its_error (self, mcp, arguments, name: str):
		result = modern (mcp, "tools/call", {"name": "item_find", "arguments": arguments}).data["result"]

		assert (result["isError"], "structuredContent" in result) == (True, False)
		assert result["content"][0]["text"].startswith (f"{name}: ")

	def test_every_one_that_is_wrong_is_told (self, mcp):
		text = modern (mcp, "tools/call", {"name": "item_find", "arguments": {"other": 1, "limit": 0}}).data["result"]["content"][0]["text"]

		assert ("other: " in text) and ("limit: " in text)

	def test_a_tool_without_arguments_takes_none (self, mcp):
		assert modern (mcp, "tools/call", {"name": "clock", "arguments": {"x": 1}}).data["result"]["isError"] is True
		assert modern (mcp, "tools/call", {"name": "clock", "arguments": {}}).data["result"]["isError"] is False
		assert modern (mcp, "tools/call", {"name": "clock", "arguments": None}).data["result"]["isError"] is False

	def test_in_the_oldest_revision_it_is_an_error_of_the_protocol (self, mcp):
		answer = before (mcp, "tools/call", {"name": "item_find", "arguments": {"limit": 11}}, version=OLDEST)

		assert (answer.status, answer.data["error"]["code"], list (answer.data["error"]["data"]["errors"])) == (200, -32602, ["limit"])

		assert before (mcp, "tools/call", {"name": "item_find", "arguments": {"limit": 11}}, version=BEFORE).data["result"]["isError"] is True

class TestTools:

	def test_it_gets_its_deadline (self, mcp):
		assert modern (mcp, "tools/call", {"name": "clock"}).data["result"]["structuredContent"] == {"seconds": 30}

	def test_what_a_tool_tells_is_its_answer (self, mcp):
		assert modern (mcp, "tools/call", {"name": "refuse"}).data["result"] == {"resultType": "complete", "content": [{"type": "text", "text": "Ask for less."}], "isError": True, "_meta": {"io.modelcontextprotocol/serverInfo": SERVER}}

	@pytest.mark.parametrize ("name, text, kind", [("broken", "The tool failed.", RuntimeError), ("slow", "The tool took too long.", TimeoutError)])
	def test_an_error_does_not_show_its_text (self, name: str, text: str, kind: type):
		seen = []

		mcp = create ()
		mcp.on_error = seen.append

		answer = modern (mcp, "tools/call", {"name": name})

		assert (answer.status, answer.data["result"]["isError"], answer.data["result"]["content"][0]["text"]) == (200, True, text)
		assert SECRET not in json.dumps (answer.data)
		assert [type (error) for error in seen] == [kind]

	def test_an_error_of_the_log_does_not_stop_the_answer (self):
		mcp = create ()
		mcp.on_error = lambda error: 1 / 0

		assert modern (mcp, "tools/call", {"name": "broken"}).data["result"]["isError"] is True

	def test_data_that_json_does_not_have (self, mcp):
		@mcp.tool ("nan")
		def nan (caller, values: dict):
			return {"value": float ("nan")}

		assert modern (mcp, "tools/call", {"name": "nan"}).data["result"]["content"][0]["text"] == "The tool failed."

	def test_two_tools_with_one_name (self, mcp):
		with pytest.raises (ValueError):
			mcp.tool ("clock") (lambda caller, values: None)

	def test_a_schema_that_is_not_one (self, mcp):
		with pytest.raises (TypeError):
			mcp.tool ("other", dict) (lambda caller, values: None)

		with pytest.raises (TypeError):
			mcp.tool ("other", output={"type": "object"}) (lambda caller, values: None)

class TestWhoCalls:

	def test_each_tool_gets_who_calls (self, mcp):
		result = modern (mcp, "tools/call", {"name": "item_find", "arguments": {"query": "a"}}, authenticate=lambda: Caller ("luz")).data["result"]

		assert result["structuredContent"]["items"] == ["luz:a"]

	@pytest.mark.parametrize ("status, headers", [
		(401, {"WWW-Authenticate": "Bearer resource_metadata=\"https://example.com/.well-known/oauth-protected-resource\", scope=\"read\""}),
		(403, {"WWW-Authenticate": "Bearer error=\"insufficient_scope\""}), (429, {"Retry-After": "30"}), (401, None)
	])
	def test_a_rejection_goes_with_its_headers_and_before_the_body_is_read (self, mcp, status: int, headers):
		answer = post (mcp, "{", authenticate=lambda: McpRejection (status, headers))

		assert (answer.status, answer.data, answer.headers) == (status, None, headers)

	@pytest.mark.parametrize ("status", [200, 400, 404, 500])
	def test_a_rejection_has_only_its_statuses (self, status: int):
		with pytest.raises (ValueError):
			McpRejection (status)

	def test_an_authentication_that_fails_does_not_show_its_text (self):
		seen = []

		mcp = create ()
		mcp.on_error = seen.append

		def authenticate ():
			raise RuntimeError (SECRET)

		answer = modern (mcp, "tools/list", authenticate=authenticate)

		assert (answer.status, answer.data, len (seen)) == (503, None, 1)

	def test_a_server_without_its_authentication_does_not_start (self, mcp):
		with pytest.raises (TypeError):
			mcp.mount (None, "/mcp", None)

		with pytest.raises (TypeError):
			mcp.mount (None, "/mcp")

class TestOrigins:

	@pytest.mark.parametrize ("origin, status", [
		(None, 200), ("", 200), ("https://app.example.com", 200), ("https://other.example.com", 403), ("http://app.example.com", 403),
		("https://app.example.com.evil.test", 403), ("null", 403), ("https://app.example.com:8443", 403)
	])
	def test_a_page_that_is_not_known_does_not_use_the_browser_of_a_person (self, mcp, origin, status: int):
		answer = before (mcp, "ping", origins=["app.example.com"]) if (origin is None) else post (
			mcp, {"jsonrpc": "2.0", "id": 3, "method": "ping"}, {"MCP-Protocol-Version": BEFORE, "Origin": origin}, origins=["app.example.com"]
		)

		assert answer.status == status

	def test_without_known_pages_none_enters_and_it_is_not_asked_who_it_is (self, mcp):
		asked = []

		answer = post (mcp, {"jsonrpc": "2.0", "id": 3, "method": "ping"}, {"Origin": "https://app.example.com"}, authenticate=lambda: asked.append (1) or Caller ("ana"))

		assert (answer.status, answer.data, asked) == (403, None, [])

def test_there_are_no_streams_nor_sessions (mcp):
	answer = mcp.other ()

	assert (answer.status, answer.data, answer.headers) == (405, None, {"Allow": "POST"})

def test_nothing_of_where_it_came_from_stays ():
	"""The server was taken from an application: its name is not in the package, its example or its tests."""
	root = Path (__file__).resolve ().parents[2]
	name = "".join (["vi", "ta"])

	paths = [*(root / "cerver" / "http" / "mcp").glob ("*.py"), root / "examples" / "agents" / "mcp.py", root / "tests" / "e2e" / "test_mcp.py", Path (__file__)]

	assert len (paths) == 7
	assert all (name not in path.read_text ().lower () for path in paths)

class TestAudit:
	"""What the audit of the 25th of December found."""

	@pytest.mark.parametrize ("caller", [None, False, 0, "", McpRejection])
	def test_an_authentication_that_returns_nobody_does_not_enter (self, mcp, caller):
		answer = modern (mcp, "tools/call", {"name": "item_find", "arguments": {}}, authenticate=lambda: caller)

		assert (answer.status, answer.data) == (401, None)

	def test_the_body_is_not_read_before_who_calls_is_known (self, mcp):
		read = []

		def body () -> str:
			read.append (1)

			return json.dumps ({"jsonrpc": "2.0", "id": 3, "method": "ping"})

		assert mcp.post (body, lambda name: None, lambda: McpRejection (401)).status == 401
		assert mcp.post (body, lambda name: "https://other.example.com" if (name == "Origin") else None, lambda: Caller ("ana")).status == 403
		assert read == []

		assert mcp.post (body, lambda name: BEFORE if (name == "MCP-Protocol-Version") else None, lambda: Caller ("ana")).status == 200
		assert read == [1]

	@pytest.mark.parametrize ("reference", ["NaN", "Infinity", "-Infinity", "1e400"])
	def test_an_id_that_json_does_not_have (self, mcp, reference: str):
		answer = post (mcp, "{\"jsonrpc\": \"2.0\", \"id\": " + reference + ", \"method\": \"ping\"}", {"MCP-Protocol-Version": BEFORE})

		assert (answer.status, answer.data["error"]["code"], answer.data["id"]) == (400, -32600, None)

	@pytest.mark.parametrize ("body", [
		{"jsonrpc": "2.0", "id": "\ud800", "method": "ping"},
		{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "item_find", "arguments": {"\ud800": 1}}},
		{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "item_find", "arguments": {"query": "\ud800"}}}
	])
	def test_every_answer_can_be_sent (self, mcp, body: dict):
		answer = post (mcp, json.dumps (body), {"MCP-Protocol-Version": BEFORE})

		assert answer.status == 200
		assert mcp_encode (answer.data).decode ("ascii")

	@pytest.mark.parametrize ("origin", [
		"https://[", "https://app.example.com:x", "//app.example.com", "app.example.com",
		"https://app.example.com/", "https://app.example.com/, https://other.example.com", "https://app.example.com?", "https://app.example.com#"
	])
	def test_an_origin_that_is_not_one_does_not_enter (self, mcp, origin: str):
		seen = []
		mcp.on_error = seen.append

		answer = post (mcp, {"jsonrpc": "2.0", "id": 3, "method": "ping"}, {"MCP-Protocol-Version": BEFORE, "Origin": origin}, origins=["app.example.com"])

		assert (answer.status, seen) == (403, [])

	def test_the_known_pages_are_a_list_and_not_a_text (self, mcp):
		with pytest.raises (TypeError, match="origins"):
			mcp.mount (None, "/mcp", lambda request: Caller ("ana"), origins="app.example.com")

		with pytest.raises (TypeError, match="HttpGroup"):
			mcp.mount (None, "/mcp", lambda request: Caller ("ana"))

	def test_an_error_has_the_id_of_its_request (self, mcp):
		answer = modern (mcp, "tools/list", headers={"MCP-Protocol-Version": "2030-01-01"}, meta={**META, "io.modelcontextprotocol/protocolVersion": "2030-01-01"})

		assert (answer.data["error"]["code"], answer.data["id"]) == (-32022, 7)

		answer = modern (mcp, "tools/call", {"name": "item_find"}, {"Mcp-Name": "clock"})

		assert (answer.data["error"]["code"], answer.data["id"]) == (-32020, 7)

	@pytest.mark.parametrize ("timeout", [None, 0, -1, "5", float ("nan")])
	def test_the_time_of_a_tool_is_checked_when_it_is_added (self, mcp, timeout):
		with pytest.raises ((TypeError, ValueError)):
			mcp.tool ("other", timeout=timeout) (lambda caller, values: None)

	def test_what_a_caller_changes_in_an_answer_is_not_of_the_server (self, mcp):
		modern (mcp, "tools/list").data["result"]["tools"][0]["inputSchema"]["properties"].clear ()
		modern (mcp, "server/discover").data["result"]["capabilities"].clear ()

		assert "limit" in modern (mcp, "tools/list").data["result"]["tools"][0]["inputSchema"]["properties"]
		assert modern (mcp, "server/discover").data["result"]["capabilities"] == {"tools": {}}

	def test_the_log_by_default_has_only_the_type_of_an_error (self, monkeypatch):
		lines = []
		monkeypatch.setattr (server_module, "cerver_log_warning", lines.append)

		modern (create (), "tools/call", {"name": "broken"})

		assert lines == [b"A request of MCP failed: RuntimeError"]

class TestSecondAudit:
	"""What the second audit of the 25th of December found."""

	def test_an_authentication_that_is_async_does_not_start (self, mcp):
		async def authenticate (request):
			return Caller ("ana")

		with pytest.raises (TypeError, match="async"):
			mcp.mount (None, "/mcp", authenticate)

	def test_what_can_be_awaited_is_nobody (self, mcp):
		async def later ():
			return Caller ("ana")

		pending = later ()

		try:
			answer = modern (mcp, "tools/call", {"name": "item_find", "arguments": {}}, authenticate=lambda: pending)

			assert (answer.status, answer.data) == (401, None)

		finally:
			pending.close ()

	@pytest.mark.parametrize ("caller", [PermissionError ("no"), McpFailure (-32600, "no"), McpResponse (401), PermissionError])
	def test_an_error_or_a_response_that_is_returned_is_nobody (self, mcp, caller):
		answer = modern (mcp, "tools/list", authenticate=lambda: caller)

		assert (answer.status, answer.data) == (401, None)

	def test_what_already_runs_in_another_place_is_nobody (self, mcp):
		answers = []

		def steps ():
			answers.append (modern (mcp, "tools/list", authenticate=lambda: running))
			yield

		running = steps ()
		next (running)
		running.close ()

		assert [(answer.status, answer.data) for answer in answers] == [(401, None)]

	def test_a_tool_without_a_schema_tells_its_errors_with_the_limits_of_a_schema (self, mcp):
		@mcp.tool ("nothing")
		def nothing (caller, values: dict):
			return {}

		arguments = {f"{index}{'x' * (HTTP_SCHEMA_NAME_SIZE * 2)}": 1 for index in range (HTTP_SCHEMA_MAX_ERRORS * 2)}
		result = modern (mcp, "tools/call", {"name": "nothing", "arguments": arguments}).data["result"]
		text = result["content"][0]["text"]

		assert (result["isError"], text.count (" is unknown.")) == (True, HTTP_SCHEMA_MAX_ERRORS)
		assert len (text) < (HTTP_SCHEMA_MAX_ERRORS * 3 * HTTP_SCHEMA_NAME_SIZE)

	@pytest.mark.parametrize ("error", [SystemExit (1), KeyboardInterrupt ()])
	def test_what_is_not_an_exception_is_answered_too (self, error: BaseException):
		seen = []

		mcp = create ()
		mcp.on_error = seen.append

		def authenticate ():
			raise error

		assert (modern (mcp, "tools/list", authenticate=authenticate).status, seen) == (503, [error])

		@mcp.tool ("leaves")
		def leaves (caller, values: dict):
			raise error

		assert modern (mcp, "tools/call", {"name": "leaves"}).data["result"]["isError"] is True

	def test_the_known_pages_are_checked_in_each_request_too (self, mcp):
		answer = post (mcp, {"jsonrpc": "2.0", "id": 3, "method": "ping"}, {"MCP-Protocol-Version": BEFORE, "Origin": "https://example.com"}, origins="app.example.com")

		assert answer.status == 503

	@pytest.mark.parametrize ("origins", [["https://app.example.com"], ["app.example.com/"], [5], [""]])
	def test_a_known_page_is_a_host (self, mcp, origins: list):
		with pytest.raises ((TypeError, ValueError)):
			mcp.mount (None, "/mcp", lambda request: Caller ("ana"), origins=origins)

	def test_what_a_list_can_not_have_is_an_error_when_it_is_added (self, mcp):
		with pytest.raises ((TypeError, ValueError)):
			mcp.tool ("other", annotations={"hint": object ()}) (lambda caller, values: None)

		with pytest.raises ((TypeError, ValueError)):
			mcp.tool ("other", annotations={"hint": float ("nan")}) (lambda caller, values: None)

		for ttl_ms in (float ("nan"), -1, "60", True):
			with pytest.raises ((TypeError, ValueError)):
				HttpMcp ("items", "1.0", ttl_ms=ttl_ms)

		for body_max in (0, -1, 1e5, "60", True):
			with pytest.raises ((TypeError, ValueError)):
				HttpMcp ("items", "1.0", body_max=body_max)

		# its bytes have to fit in the limit of cerver
		assert HttpMcp ("items", "1.0", body_max=sys.maxsize // 4).body_max == sys.maxsize // 4

		for body_max in ((sys.maxsize // 4) + 1, (1 << 62) + 1, 1 << 64):
			with pytest.raises (ValueError, match="fit"):
				HttpMcp ("items", "1.0", body_max=body_max)

	def test_who_the_authentication_lets_in_is_written_where_it_is_given (self):
		text = " ".join (HttpMcp.mount.__doc__.split ())

		assert "anyone who reaches the route" in text
		assert ("401" in text) and ("503" in text) and ("async" in text)

class TestThirdAudit:
	"""What the third audit of the 25th of December found."""

	def test_an_error_of_the_protocol_raised_by_the_authentication_is_one_more_error (self):
		seen = []

		mcp = create ()
		mcp.on_error = seen.append

		def authenticate ():
			raise McpFailure (-32600, SECRET)

		answer = modern (mcp, "tools/list", authenticate=authenticate)

		assert (answer.status, answer.data, len (seen)) == (503, None, 1)

	def test_what_is_made_by_steps_is_nobody (self, mcp):
		def steps ():
			yield Caller ("ana")

		async def later ():
			yield Caller ("ana")

		for caller in (steps (), later ()):
			assert modern (mcp, "tools/list", authenticate=lambda: caller).status == 401

		for authenticate in (steps, later):
			with pytest.raises (TypeError):
				mcp.mount (None, "/mcp", authenticate)

	def test_an_object_that_is_called_as_async_does_not_start (self, mcp):
		class Authentication:

			async def __call__ (self, request):
				return Caller ("ana")

		with pytest.raises (TypeError, match="async"):
			mcp.mount (None, "/mcp", Authentication ())

	def test_what_was_not_awaited_is_closed (self, mcp, recwarn):
		async def later ():
			return Caller ("ana")

		assert modern (mcp, "tools/list", authenticate=lambda: later ()).status == 401

		gc.collect ()

		assert [warning for warning in recwarn.list if ("never awaited" in str (warning.message))] == []

	def test_a_class_that_is_returned_is_written_as_nobody (self):
		assert "a class" in " ".join (HttpMcp.mount.__doc__.split ())

class TestFourthAudit:
	"""The minor findings of the fourth audit of the 25th of December."""

	def test_what_can_be_awaited_and_is_not_a_coroutine_is_nobody_but_is_not_closed (self, mcp):
		class Pool:

			closed = False

			def __await__ (self):
				yield

			def close (self):
				self.closed = True

		pool = Pool ()

		assert modern (mcp, "tools/list", authenticate=lambda: pool).status == 401
		assert pool.closed is False

	def test_a_class_is_an_authentication_that_is_called_at_once (self, mcp):
		class Authenticated:

			def __init__ (self, request):
				self.request = request

			async def __call__ (self):
				return None

		with pytest.raises (TypeError, match="HttpGroup"):
			mcp.mount (None, "/mcp", Authenticated)

	def test_the_body_is_not_read_when_the_authentication_raises (self):
		read = []

		mcp = create ()
		mcp.on_error = lambda error: None

		def authenticate ():
			raise McpFailure (-32600, SECRET)

		assert mcp.post (lambda: read.append (1), lambda name: None, authenticate).status == 503
		assert read == []
