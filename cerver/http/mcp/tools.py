"""The tools of an MCP server: what each one receives, how it is called and how its answer is told."""

import copy
import inspect
import json
import math
import time
from typing import Any, Callable

from ..openapi import http_openapi_schema
from ..schemas import HTTP_SCHEMA_NAME_SIZE, HTTP_SCHEMA_UNKNOWN, HttpSchema, HttpSchemaError, HttpSchemaErrors

__all__ = [
	"MCP_TOOL_TIMEOUT", "MCP_TOOL_FAILED", "MCP_TOOL_TIMED_OUT",
	"McpToolError", "McpTool",
	"mcp_result", "mcp_problem"
]

# the seconds that a tool has by default, it gets them as its deadline
MCP_TOOL_TIMEOUT = 30

# what is told of an error of a tool, whose own text is never shown
MCP_TOOL_FAILED = "The tool failed."
MCP_TOOL_TIMED_OUT = "The tool took too long."

MCP_TOOL_ARGUMENTS = "The arguments must be an object."

MCP_TOOL_DEADLINE = "deadline"

MCP_EMPTY_SCHEMA = {"type": "object", "additionalProperties": False}

class McpToolError (Exception):
	"""Raised by a tool with what its caller can correct or tell: its text is the answer, with isError."""

def mcp_result (data: Any, structured: bool = True) -> dict:
	"""Returns the result of a tool with its data twice: with its shape, and as text for the client that only reads text.

	Args:
		data: What the tool returned, already as what a JSON has.
		structured: False to send only the text.
	"""
	result = {"content": [{"type": "text", "text": json.dumps (data, ensure_ascii=False, allow_nan=False)}], "isError": False}

	if (structured):
		result["structuredContent"] = data

	return result

def mcp_problem (text: str) -> dict:
	"""Returns the result of a tool that could not answer, the model reads its text."""
	return {"content": [{"type": "text", "text": text}], "isError": True}

def mcp_schema_check (schema: Any, what: str) -> None:
	if ((schema is not None) and (not ((isinstance (schema, type)) and (issubclass (schema, HttpSchema))))):
		raise TypeError (f"The {what} of a tool is an HttpSchema")

class McpTool:
	"""A tool of an MCP server, made by HttpMcp.tool ().

	Attributes:
		name: Its name.
		function: The function (caller, values), with a deadline argument when it wants it.
		schema: The HttpSchema of its arguments, None when it takes none.
		output: The HttpSchema of its data, None when it is not declared.
		timeout: The seconds that it has.
	"""

	def __init__ (
		self, name: str, function: Callable, schema: type | None = None,
		description: str | None = None, title: str | None = None,
		output: type | None = None, annotations: dict | None = None,
		timeout: float = MCP_TOOL_TIMEOUT
	):
		mcp_schema_check (schema, "schema")
		mcp_schema_check (output, "output")

		if ((not isinstance (name, str)) or (not name)):
			raise ValueError ("A tool needs a name")

		if ((isinstance (timeout, bool)) or (not isinstance (timeout, (int, float)))):
			raise TypeError ("The time of a tool is a number of seconds")

		if ((not math.isfinite (timeout)) or (timeout <= 0)):
			raise ValueError ("The time of a tool is more than zero")

		self.name = name
		self.function = function
		self.schema = schema
		self.output = output
		self.timeout = timeout

		self.takes_deadline = MCP_TOOL_DEADLINE in inspect.signature (function).parameters

		self.definition = {"name": name}

		if (title):
			self.definition["title"] = title

		description = description or inspect.getdoc (function)
		if (description):
			self.definition["description"] = description

		# an argument that the schema does not have is rejected: if it was ignored, the model would believe that its filter was used
		self.definition["inputSchema"] = http_openapi_schema (schema, strict=True) if (schema is not None) else dict (MCP_EMPTY_SCHEMA)

		if (output is not None):
			self.definition["outputSchema"] = http_openapi_schema (output)

		if (annotations):
			self.definition["annotations"] = dict (annotations)

		# what a list can not have is an error here, and not in each request
		json.dumps (self.definition, allow_nan=False)

	def describe (self) -> dict:
		"""Returns the definition of the tool for a list, a new one each time."""
		return copy.deepcopy (self.definition)

	def values (self, arguments: Any) -> dict:
		"""Returns the value of each argument by its name, with its default when it was not given.

		Raises:
			HttpSchemaError: With every argument that is unknown, missing or wrong.
		"""
		arguments = arguments if (arguments is not None) else {}

		if (not isinstance (arguments, dict)):
			raise HttpSchemaError ({"arguments": MCP_TOOL_ARGUMENTS})

		if (self.schema is None):
			# the same limits of a schema: the names are of the client
			errors = HttpSchemaErrors ()
			for name in arguments:
				if (errors.is_full ()):
					break

				errors.add (name[:HTTP_SCHEMA_NAME_SIZE], HTTP_SCHEMA_UNKNOWN)

			if (errors.count > 0):
				raise HttpSchemaError (errors)

			return {}

		parsed = self.schema.parse (arguments, strict=True)

		return {name: getattr (parsed, name) for name in self.schema.http_fields}

	def call (self, caller: Any, values: dict, on_error: Callable[[BaseException], None]) -> dict:
		"""Calls the tool and returns its result, also when it fails.

		Args:
			caller: Who calls, what the authentication of the server returned.
			values: The arguments, from values ().
			on_error: Called with an exception that is not a McpToolError, whose text is not answered.
		"""
		result = None

		try:
			if (self.takes_deadline):
				data = self.function (caller, values, deadline=time.monotonic () + self.timeout)

			else:
				data = self.function (caller, values)

			data = data.dump () if (isinstance (data, HttpSchema)) else data

			result = mcp_result (data, (self.output is not None) or (isinstance (data, dict)))

		except McpToolError as problem:
			result = mcp_problem (str (problem))

		except TimeoutError as error:
			on_error (error)

			result = mcp_problem (MCP_TOOL_TIMED_OUT)

		# also a SystemExit: the request would not have its response
		except BaseException as error:
			on_error (error)

			result = mcp_problem (MCP_TOOL_FAILED)

		return result
