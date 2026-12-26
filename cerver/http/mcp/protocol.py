"""The messages of the Model Context Protocol over HTTP, without sessions or streams.

A request is one JSON-RPC message that is answered whole. The current revision of the protocol
says its version in each request; the ones of before begin with initialize, and nothing is
kept from it. Nothing here uses cerver: a request is its body and a function that returns its headers.
"""

import base64
import binascii
import json
import math
from typing import Any, Callable, NamedTuple, Optional

__all__ = [
	"MCP_VERSION", "MCP_VERSIONS_BEFORE", "MCP_VERSIONS",
	"MCP_PARSE_ERROR", "MCP_INVALID_REQUEST", "MCP_METHOD_NOT_FOUND", "MCP_INVALID_PARAMS",
	"MCP_HEADER_MISMATCH", "MCP_UNSUPPORTED_VERSION",
	"MCP_HEADER_VERSION", "MCP_HEADER_METHOD", "MCP_HEADER_NAME",
	"MCP_BODY_MAX", "MCP_LIST_TTL_MS",
	"McpFailure", "McpMessage", "McpInfo",
	"mcp_header", "mcp_body", "mcp_message", "mcp_initialize", "mcp_discover", "mcp_error", "mcp_encode"
]

# the revision where each request says its version
MCP_VERSION = "2026-07-28"

# the ones that begin with initialize, the newest first
MCP_VERSIONS_BEFORE = ("2025-11-25", "2025-06-18")

MCP_VERSIONS = (MCP_VERSION, *MCP_VERSIONS_BEFORE)

MCP_META = "_meta"
MCP_META_VERSION = "io.modelcontextprotocol/protocolVersion"
MCP_META_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
MCP_META_SERVER = "io.modelcontextprotocol/serverInfo"

MCP_HEADER_VERSION = "MCP-Protocol-Version"
MCP_HEADER_METHOD = "Mcp-Method"
MCP_HEADER_NAME = "Mcp-Name"

# a header value with other characters comes in base64 between them
MCP_ENCODED_START = "=?base64?"
MCP_ENCODED_END = "?="

MCP_RPC = "2.0"

MCP_PARSE_ERROR = -32700
MCP_INVALID_REQUEST = -32600
MCP_METHOD_NOT_FOUND = -32601
MCP_INVALID_PARAMS = -32602
MCP_HEADER_MISMATCH = -32020
MCP_UNSUPPORTED_VERSION = -32022

MCP_METHOD_DISCOVER = "server/discover"
MCP_METHOD_INITIALIZE = "initialize"
MCP_METHOD_PING = "ping"
MCP_METHOD_LIST = "tools/list"
MCP_METHOD_CALL = "tools/call"

MCP_RESULT_TYPE = "resultType"
MCP_RESULT_COMPLETE = "complete"

MCP_CACHE_PUBLIC = "public"

MCP_STATUS_OK = 200
MCP_STATUS_BAD_REQUEST = 400
MCP_STATUS_NOT_FOUND = 404

MCP_BODY_MAX = 64 * 1024

# how long a client can keep what the server says of itself and its tools
MCP_LIST_TTL_MS = 60 * 60 * 1000

MCP_REQUESTED_MAX = 40

TEXT_ENCODING = "ascii"

def mcp_capabilities () -> dict:
	"""Returns what a server has: only tools."""
	return {"tools": {}}

class McpFailure (Exception):
	"""An error of the protocol, with its HTTP status.

	Attributes:
		code: The code of JSON-RPC.
		status: The HTTP status of its response.
		data: The data of the error, None without it.
		reference: The id of its request, None when it could not be read.
	"""

	def __init__ (self, code: int, message: str, status: int = MCP_STATUS_BAD_REQUEST, data: dict | None = None):
		super ().__init__ (message)

		self.code = code
		self.status = status
		self.data = data
		self.reference = None

class McpMessage (NamedTuple):
	"""A JSON-RPC message of a request, already checked.

	Attributes:
		reference: Its id, None in a notification.
		method: Its method.
		params: Its params, an empty dict without them.
		modern: True when it is of the current revision.
		version: The version of the protocol that it speaks, None in an initialize.
	"""

	reference: Any
	method: str
	params: dict
	modern: bool
	version: Optional[str]

	def is_notification (self) -> bool:
		return self.reference is None

class McpInfo (NamedTuple):
	"""What a server says of itself."""

	name: str
	version: str
	title: Optional[str] = None
	instructions: Optional[str] = None
	ttl_ms: int = MCP_LIST_TTL_MS

	def server (self) -> dict:
		return {"name": self.name, "title": self.title or self.name, "version": self.version}

def mcp_header (headers: Callable[[str], Optional[str]], name: str) -> str | None:
	"""Returns the value of a header of MCP, decoded when it came in base64.

	Args:
		headers: Returns the value of a header of the request by its name, None without it.
		name: The name of the header.

	Returns:
		The value, None if the request does not have it or it can not be decoded.
	"""
	value = headers (name)

	if (not value):
		return None

	if ((not value.startswith (MCP_ENCODED_START)) or (not value.endswith (MCP_ENCODED_END))):
		return value

	result = None

	try:
		result = base64.b64decode (value[len (MCP_ENCODED_START):-len (MCP_ENCODED_END)], validate=True).decode ("utf-8")

	except (binascii.Error, ValueError):
		pass

	return result

def mcp_body (body: str | None, body_max: int = MCP_BODY_MAX) -> dict:
	"""Returns the JSON-RPC message of the body of a request.

	Raises:
		McpFailure: If the body is too big, is not JSON or is not one message with its method.
	"""
	body = body or ""

	if (len (body) > body_max):
		raise McpFailure (MCP_INVALID_REQUEST, "The request is too big")

	message = None
	parsed = True

	try:
		message = json.loads (body)

	except (ValueError, RecursionError):
		parsed = False

	if (not parsed):
		raise McpFailure (MCP_PARSE_ERROR, "The body is not JSON")

	if ((not isinstance (message, dict)) or (message.get ("jsonrpc") != MCP_RPC) or (not isinstance (message.get ("method"), str))):
		raise McpFailure (MCP_INVALID_REQUEST, "The body must be one JSON-RPC request")

	reference = message.get ("id")
	if ((reference is not None) and ((isinstance (reference, bool)) or (not isinstance (reference, (str, int, float))))):
		raise McpFailure (MCP_INVALID_REQUEST, "The id must be a text or a number")

	# JSON does not have them, and the answer could not have the id
	if ((isinstance (reference, float)) and (not math.isfinite (reference))):
		raise McpFailure (MCP_INVALID_REQUEST, "The id must be a text or a number")

	return message

def mcp_unsupported (version: Any) -> McpFailure:
	return McpFailure (
		MCP_UNSUPPORTED_VERSION, "Unsupported protocol version",
		data={"supported": list (MCP_VERSIONS), "requested": str (version)[:MCP_REQUESTED_MAX]}
	)

def mcp_modern_check (headers: Callable[[str], Optional[str]], message: dict, meta: dict) -> None:
	"""Checks a request of the current revision: its headers say the same as its body.

	Raises:
		McpFailure: If its _meta is not whole, a header is missing or different, or the version is another one.
	"""
	version = meta.get (MCP_META_VERSION)

	if ((not isinstance (version, str)) or (not isinstance (meta.get (MCP_META_CAPABILITIES), dict))):
		raise McpFailure (MCP_INVALID_PARAMS, f"_meta must have {MCP_META_VERSION} and {MCP_META_CAPABILITIES}")

	expected = [(MCP_HEADER_VERSION, version), (MCP_HEADER_METHOD, message["method"])]

	if (message["method"] == MCP_METHOD_CALL):
		expected.append ((MCP_HEADER_NAME, message["params"].get ("name")))

	for name, value in expected:
		if (mcp_header (headers, name) != value):
			raise McpFailure (MCP_HEADER_MISMATCH, f"{name} does not match the body")

	if (version != MCP_VERSION):
		raise mcp_unsupported (version)

def mcp_message (body: str | None, headers: Callable[[str], Optional[str]], body_max: int = MCP_BODY_MAX) -> McpMessage:
	"""Returns the message of a request, with its version checked.

	Args:
		body: The body of the request.
		headers: Returns the value of a header of the request by its name, None without it.
		body_max: The most characters of a body.

	Raises:
		McpFailure: With the error of the protocol and its HTTP status.
	"""
	message = mcp_body (body, body_max)

	try:
		return mcp_message_check (message, headers)

	except McpFailure as failure:
		# the error of a request that could be read is answered with its id
		failure.reference = message.get ("id")

		raise

def mcp_message_check (message: dict, headers: Callable[[str], Optional[str]]) -> McpMessage:
	"""Returns the message of a body that is one JSON-RPC request, with its params and its version checked."""
	params = message.get ("params")
	params = params if (params is not None) else {}

	if (not isinstance (params, dict)):
		raise McpFailure (MCP_INVALID_PARAMS, "params must be an object")

	message["params"] = params

	meta = params.get (MCP_META)
	meta = meta if (isinstance (meta, dict)) else {}

	method = message["method"]
	header = mcp_header (headers, MCP_HEADER_VERSION)

	modern = (MCP_META_VERSION in meta) or (header == MCP_VERSION) or (method == MCP_METHOD_DISCOVER)
	version = MCP_VERSION if (modern) else header

	if (modern):
		if ("id" in message):
			mcp_modern_check (headers, message, meta)

	elif (method == MCP_METHOD_INITIALIZE):
		version = None

	elif (header is None):
		# the version of a request without it is one from before the ones that are spoken here
		raise McpFailure (MCP_HEADER_MISMATCH, f"{MCP_HEADER_VERSION} is missing")

	elif (header not in MCP_VERSIONS_BEFORE):
		raise mcp_unsupported (header)

	return McpMessage (message.get ("id"), method, params, modern, version)

def mcp_initialize (info: McpInfo, params: dict) -> dict:
	"""Returns the result of the initialize of the revisions of before: the version that was asked when it is spoken, the newest of them otherwise."""
	asked = params.get ("protocolVersion")

	result = {
		"protocolVersion": asked if (asked in MCP_VERSIONS_BEFORE) else MCP_VERSIONS_BEFORE[0],
		"capabilities": mcp_capabilities (), "serverInfo": info.server ()
	}

	if (info.instructions):
		result["instructions"] = info.instructions

	return result

def mcp_discover (info: McpInfo) -> dict:
	"""Returns the result of server/discover."""
	result = {"supportedVersions": [MCP_VERSION], "capabilities": mcp_capabilities (), "ttlMs": info.ttl_ms, "cacheScope": MCP_CACHE_PUBLIC}

	if (info.instructions):
		result["instructions"] = info.instructions

	return result

def mcp_complete (info: McpInfo, result: dict) -> dict:
	"""Returns a result of the current revision: with its type and who answers."""
	meta = {**result.get (MCP_META, {}), MCP_META_SERVER: info.server ()}

	return {MCP_RESULT_TYPE: MCP_RESULT_COMPLETE, **result, MCP_META: meta}

def mcp_reply (reference: Any, content: dict) -> dict:
	return {"jsonrpc": MCP_RPC, "id": reference, **content}

def mcp_error (failure: McpFailure) -> dict:
	"""Returns the JSON-RPC error of a failure, with the id of its request when it was read."""
	error = {"code": failure.code, "message": str (failure)}

	if (failure.data):
		error["data"] = failure.data

	return mcp_reply (failure.reference, {"error": error})

def mcp_encode (data: Any) -> bytes:
	"""Returns the body of an answer: only ASCII, so a text that utf-8 does not have, like half of a pair, can always be sent.

	Raises:
		ValueError: If the data has a number that JSON does not have.
	"""
	return json.dumps (data, ensure_ascii=True, allow_nan=False).encode (TEXT_ENCODING)
