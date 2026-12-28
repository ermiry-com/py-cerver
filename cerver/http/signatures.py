"""Signed links and signed requests: a link of a download that ends by itself, and a request that proves who sent it.

The query is signed as it arrives, without decoding it: only the link exactly as signed_url () made it is valid, and
"%66ile=a" is not it although cerver decodes it to "file=a". A query with a repeated name or with a piece without its
"=" is not valid, a handler would see another query.

The path is signed as it arrives too: cerver does not join slashes nor resolve ".." segments, and a path that is
written in another way is another one, or none of the routes.

A signed link is a key: who has it, gets in. The log of cerver does not keep the query of a request, but the default
format of nginx does; log "$uri" instead of "$request" in the locations that serve signed links. The path is signed as
it reaches cerver, so a proxy must not rewrite it.

A signed request can be repeated while its time is inside the margin: what must not run twice needs an HttpIdempotency.
"""

import functools
import hashlib
import hmac
import inspect
import re
import time

from typing import Any, Callable
from urllib.parse import quote_plus

from ..lib import lib_text
from ..types.string import string_bytes

from .requests.body import http_request_get_body
from .requests.getters import http_request_get_method
from .requests.methods import http_request_method_to_string
from .requests.query import http_request_get_query
from .requests.values import http_request_content_type_is_multi_part, http_request_get_custom_header_string
from .requests.values import http_request_get_url_string
from .responses.json import http_response_json_send
from .results import HTTP_JSON_RESPONDED, HttpResult, http_json_guard, http_json_reject, http_json_starts
from .status import HTTP_STATUS_FORBIDDEN

__all__ = [
	"SIGNATURE_KEY_MIN_SIZE", "SIGNATURE_URL_EXPIRES", "SIGNATURE_REQUEST_MARGIN",
	"SIGNATURE_QUERY_EXPIRES", "SIGNATURE_QUERY_KEY", "SIGNATURE_QUERY_SIGNATURE",
	"SIGNATURE_HEADER_TIME", "SIGNATURE_HEADER_KEY", "SIGNATURE_HEADER_SIGNATURE",
	"HTTP_SIGNED_FORBIDDEN", "HTTP_SIGNED_URL_HEADERS",
	"SignatureKeys", "signature_text", "signature_query",
	"signed_url", "signed_url_verify", "signed_request_headers", "signed_request_verify",
	"http_signed_url", "http_signed_request"
]

# a shorter secret is not accepted
SIGNATURE_KEY_MIN_SIZE = 32

# how long a link lives when its time is not given, in seconds
SIGNATURE_URL_EXPIRES = 300

# how far the time of a signed request can be from the one of the server, in seconds
SIGNATURE_REQUEST_MARGIN = 300

# the values that a signed link has in its query
SIGNATURE_QUERY_EXPIRES = "expires"
SIGNATURE_QUERY_KEY = "key"
SIGNATURE_QUERY_SIGNATURE = "signature"

SIGNATURE_QUERY_NAMES = (SIGNATURE_QUERY_EXPIRES, SIGNATURE_QUERY_KEY, SIGNATURE_QUERY_SIGNATURE)

# the headers of a signed request
SIGNATURE_HEADER_TIME = "X-Signature-Time"
SIGNATURE_HEADER_KEY = "X-Signature-Key"
SIGNATURE_HEADER_SIGNATURE = "X-Signature"

# what is signed starts with what it is, so the signature of a link is never the one of a request
SIGNATURE_URL_CONTEXT = b"cerver-url-1"
SIGNATURE_REQUEST_CONTEXT = b"cerver-request-1"

# the body of the 403 of a link or a request that is expired or not valid, it does not say which
HTTP_SIGNED_FORBIDDEN = {"error": "Forbidden!"}

# what the response of a signed link has, so the link is not kept nor sent to other sites
HTTP_SIGNED_URL_HEADERS = {"Referrer-Policy": "no-referrer", "Cache-Control": "private"}

SIGNATURE_KEY_ID = re.compile ("[A-Za-z0-9._-]{1,64}")

GET_METHOD = "GET"
HEAD_METHOD = "HEAD"

QUERY_START = "?"
QUERY_SEPARATOR = "&"
QUERY_ASSIGN = "="

# the biggest time that a client gives, in digits
TIME_SIZE = 12

TEXT_ENCODING = "utf-8"

class SignatureKeys:
	"""The secrets that sign and verify, each one with its id: several at once change them without breaking a link.

	Example:
		keys = SignatureKeys ({"2026-12": new_secret, "2026-11": old_secret})

	The first one signs and all of them verify.

	Attributes:
		keys: The secrets by their id, as bytes.
		first: The id of the one that signs.
	"""

	def __init__ (self, keys: dict):
		"""Keeps the secrets.

		Args:
			keys: The secrets by their id, a str or bytes of at least SIGNATURE_KEY_MIN_SIZE bytes each. An id has up to
				64 letters, digits, dots, hyphens and underscores.

		Raises:
			ValueError: If there are no keys, an id is not valid or a secret is too short.
		"""
		if (not keys):
			raise ValueError ("There are no keys")

		self.keys = {}

		for key_id, secret in keys.items ():
			if ((not isinstance (key_id, str)) or (SIGNATURE_KEY_ID.fullmatch (key_id) is None)):
				raise ValueError (f"{key_id!r} is not the id of a key")

			if (not isinstance (secret, (str, bytes, bytearray))):
				raise ValueError (f"The key {key_id} is not a text nor bytes")

			secret = secret.encode (TEXT_ENCODING) if (isinstance (secret, str)) else bytes (secret)
			if (len (secret) < SIGNATURE_KEY_MIN_SIZE):
				raise ValueError (f"The key {key_id} has less than {SIGNATURE_KEY_MIN_SIZE} bytes")

			self.keys[key_id] = secret

		self.first = next (iter (self.keys))

	def signature (self, key_id: str, text: bytes) -> str:
		"""Returns the HMAC-SHA256 of a text with a key, in hexadecimal."""
		return hmac.new (self.keys[key_id], text, hashlib.sha256).hexdigest ()

	def verify (self, key_id: str | None, text: bytes, signature: str | None) -> bool:
		"""Returns if a signature is the one of a text with one of the keys.

		Args:
			key_id: The id of the key that signed.
			text: What was signed.
			signature: The signature, in hexadecimal.
		"""
		result = False

		if ((key_id in self.keys) and isinstance (signature, str)):
			expected = self.signature (key_id, text)
			result = hmac.compare_digest (expected.encode (TEXT_ENCODING), signature.encode (TEXT_ENCODING, "replace"))

		return result

def signature_text (*parts: str | bytes) -> bytes:
	"""Returns the text that is signed: each part after its length, so two different requests never give the same one.

	Args:
		*parts: The parts, a str is its utf-8.
	"""
	result = b""

	for part in parts:
		value = part.encode (TEXT_ENCODING) if (isinstance (part, str)) else part
		result += str (len (value)).encode (TEXT_ENCODING) + b":" + value

	return result

def signature_query (pairs: list, skip: str | None = None) -> bytes:
	"""Returns the pairs of a query as they are signed: in the order of their names.

	Args:
		pairs: The (name, value) pairs as they are in the query, encoded and with each name once.
		skip: A name that is not signed, the one of the signature of a link.
	"""
	parts = []

	for name, value in sorted (pairs):
		if (name != skip):
			parts += [name, value]

	return signature_text (*parts)

def signature_names (pairs: list) -> set | None:
	"""Returns the names of the pairs of a query, None when one is empty or it is there twice."""
	names = {name for name, _ in pairs}

	return names if ((len (names) == len (pairs)) and ("" not in names)) else None

def signature_pairs (query: dict | list | None) -> list:
	"""Returns the pairs of the query of who signs as they are sent, encoded.

	Raises:
		ValueError: If a name is empty or it is there twice.
	"""
	pairs = query.items () if (isinstance (query, dict)) else (query or ())

	result = [(quote_plus (str (name)), quote_plus (str (value))) for name, value in pairs]

	if (signature_names (result) is None):
		raise ValueError ("Each value of a signed query has its own name")

	return result

def signature_raw_pairs (query: str | None) -> list | None:
	"""Returns the pairs of a raw query as cerver splits it, without decoding them.

	Args:
		query: The raw query of a request.

	Returns:
		The (name, value) pairs, None when a name is empty, it is there twice or it has no "=": a handler would see
		another query.
	"""
	result = []

	complete = True

	if (query):
		for part in query.split (QUERY_SEPARATOR):
			name, assign, value = part.partition (QUERY_ASSIGN)
			result.append ((name, value))

			# cerver does not have a piece without its "=", for a handler it is not an empty value
			complete = complete and bool (assign)

	return result if (complete and (signature_names (result) is not None)) else None

def signature_query_text (pairs: list) -> str:
	"""Returns the query of some encoded pairs."""
	return QUERY_SEPARATOR.join (name + QUERY_ASSIGN + value for name, value in pairs)

def signature_methods (method: str) -> tuple:
	"""Returns the methods whose link is the one of a request: its own, and for a HEAD also the one of its GET."""
	method = method.upper ()

	return (HEAD_METHOD, GET_METHOD) if (method == HEAD_METHOD) else (method, )

def signed_url_text (method: str, path: str, pairs: list, expires: int, key_id: str) -> bytes:
	"""Returns what the signature of a link signs."""
	return signature_text (
		SIGNATURE_URL_CONTEXT, method.upper (), path, signature_query (pairs, SIGNATURE_QUERY_SIGNATURE),
		str (expires), key_id
	)

def signed_url (
	keys: SignatureKeys, path: str, expires: int = SIGNATURE_URL_EXPIRES,
	method: str = GET_METHOD, query: dict | list | None = None, now: float | None = None
) -> str:
	"""Returns a link that ends by itself.

	Example:
		link = signed_url (keys, "/api/reports/42/file", expires=300)

	Args:
		keys: The SignatureKeys, the first one signs.
		path: The path as it reaches cerver, without a query.
		expires: How long the link lives, in seconds.
		method: The method of the request, the link of a GET is also the one of its HEAD, and not the other way.
		query: The other values of the query, they are signed too.
		now: The time when it is signed, the one of the clock by default.

	Returns:
		The path with its query: the values, when it expires, the id of the key and the signature.

	Raises:
		ValueError: If the path has a query, or the query has a value of the signature or a name twice.
	"""
	if (QUERY_START in path):
		raise ValueError ("The values of the query of a signed link are given apart")

	pairs = signature_pairs (query)
	for name, _ in pairs:
		if (name in SIGNATURE_QUERY_NAMES):
			raise ValueError (f"{name} is a value of the signature")

	end = int (time.time () if (now is None) else now) + int (expires)

	pairs += [(SIGNATURE_QUERY_EXPIRES, str (end)), (SIGNATURE_QUERY_KEY, keys.first)]
	signature = keys.signature (keys.first, signed_url_text (method, path, pairs, end, keys.first))

	return path + QUERY_START + signature_query_text (pairs + [(SIGNATURE_QUERY_SIGNATURE, signature)])

def signature_only (pairs: list, name: str) -> str | None:
	"""Returns the value of a name of the pairs of a query, None when it is not there."""
	return dict (pairs).get (name)

def signature_time (text: str | None) -> int | None:
	"""Returns a time of the client in seconds, None when it is not a number of digits."""
	valid = (text is not None) and text.isascii () and text.isdigit () and (len (text) <= TIME_SIZE)

	return int (text) if (valid) else None

def signed_url_verify (
	keys: SignatureKeys, method: str, path: str, query: str | None, now: float | None = None
) -> bool:
	"""Returns if a link is signed by one of the keys and it has not expired.

	Args:
		keys: The SignatureKeys.
		method: The method of the request.
		path: The path as it reached cerver.
		query: The raw query of the request.
		now: The time of the check, the one of the clock by default.
	"""
	result = False

	pairs = signature_raw_pairs (query)

	if (pairs is not None):
		expires = signature_time (signature_only (pairs, SIGNATURE_QUERY_EXPIRES))
		key_id = signature_only (pairs, SIGNATURE_QUERY_KEY)
		signature = signature_only (pairs, SIGNATURE_QUERY_SIGNATURE)

		if ((expires is not None) and (key_id is not None)):
			# the signature is checked also for an expired link, the time of the answer does not say which one failed
			valid = any ([
				keys.verify (key_id, signed_url_text (signed, path, pairs, expires, key_id), signature)
				for signed in signature_methods (method)
			])

			result = valid and ((time.time () if (now is None) else now) < expires)

	return result

def signed_request_text (method: str, path: str, pairs: list, moment: int, key_id: str, body: bytes) -> bytes:
	"""Returns what the signature of a request signs, with the hash of its body."""
	return signature_text (
		SIGNATURE_REQUEST_CONTEXT, method.upper (), path, signature_query (pairs),
		str (moment), key_id, hashlib.sha256 (body).hexdigest ()
	)

def signed_request_headers (
	keys: SignatureKeys, method: str, path: str,
	query: dict | list | None = None, body: bytes | str = b"", now: float | None = None
) -> dict:
	"""Returns the headers that sign a request, for who sends it.

	Example:
		headers = signed_request_headers (keys, "POST", "/api/items", body=body)

	Args:
		keys: The SignatureKeys, the first one signs.
		method: The method of the request.
		path: The path as it reaches cerver, without a query.
		query: The values of the query, send them encoded like signed_url () does: with quote_plus ().
		body: The body exactly as it is sent, a multipart one can not be signed.
		now: The time when it is signed, the one of the clock by default.

	Returns:
		The headers: the time, the id of the key and the signature.
	"""
	body = body.encode (TEXT_ENCODING) if (isinstance (body, str)) else body
	moment = int (time.time () if (now is None) else now)

	text = signed_request_text (method, path, signature_pairs (query), moment, keys.first, body)

	return {
		SIGNATURE_HEADER_TIME: str (moment),
		SIGNATURE_HEADER_KEY: keys.first,
		SIGNATURE_HEADER_SIGNATURE: keys.signature (keys.first, text)
	}

def signed_request_verify (
	keys: SignatureKeys, method: str, path: str, query: str | None, body: bytes | None, headers: dict,
	margin: int = SIGNATURE_REQUEST_MARGIN, now: float | None = None
) -> bool:
	"""Returns if a request is signed by one of the keys and its time is inside the margin.

	Args:
		keys: The SignatureKeys.
		method: The method of the request.
		path: The path as it reached cerver.
		query: The raw query of the request.
		body: The body as it arrived.
		headers: The SIGNATURE_HEADER_* headers of the request, by their name.
		margin: How far its time can be from now, before or after, in seconds.
		now: The time of the check, the one of the clock by default.
	"""
	result = False

	moment = signature_time (headers.get (SIGNATURE_HEADER_TIME))
	key_id = headers.get (SIGNATURE_HEADER_KEY)

	pairs = signature_raw_pairs (query)

	if ((moment is not None) and (key_id is not None) and (pairs is not None)):
		text = signed_request_text (method, path, pairs, moment, key_id, body or b"")

		valid = keys.verify (key_id, text, headers.get (SIGNATURE_HEADER_SIGNATURE))
		result = valid and (abs ((time.time () if (now is None) else now) - moment) <= margin)

	return result

def http_signed_method (request: int) -> str:
	"""Returns the name of the method of a request."""
	return lib_text (http_request_method_to_string (http_request_get_method (request))) or ""

def http_signed_query (request: int) -> str | None:
	"""Returns the raw query of a request, empty when it has none and None when it is not text: it is never taken as
	a request without a query.
	"""
	result = ""

	query = string_bytes (http_request_get_query (request))
	if (query):
		try:
			result = query.decode (TEXT_ENCODING)

		except UnicodeDecodeError:
			result = None

	return result

def http_signed_forbid (http_receive: int) -> Any:
	"""Answers the 403 of a signature, the same one for every reason."""
	http_json_reject ()

	http_response_json_send (http_receive, HTTP_STATUS_FORBIDDEN, HTTP_SIGNED_FORBIDDEN)

	return HTTP_JSON_RESPONDED

def http_signed_url_result (result: Any) -> Any:
	"""Returns what a handler returned with the headers of a signed link, the ones that it set are kept."""
	if (result is not HTTP_JSON_RESPONDED):
		if (not isinstance (result, HttpResult)):
			result = HttpResult (result)

		names = {str (name).lower () for name in (result.headers or {})}
		headers = {name: value for name, value in HTTP_SIGNED_URL_HEADERS.items () if (name.lower () not in names)}

		result.headers = {**headers, **(result.headers or {})}

	return result

async def http_signed_url_awaited (awaitable: Any) -> Any:
	"""Returns what an async handler returned with the headers of a signed link."""
	return http_signed_url_result (await awaitable)

def http_signed_guard (handler: Callable) -> Callable:
	"""Marks the handler of a signature, an HttpJson with once does not go above it."""
	handler.http_signed = True

	return http_json_guard (handler)

def http_signed_url (keys: SignatureKeys) -> Callable:
	"""Returns a decorator of a handler that only runs with a link that signed_url () made.

	Example:
		@api.get ("/reports/:id/file")
		@http_signed_url (keys)
		def report_file (http_receive, request): ...

	An expired link and one that is not valid answer the same 403. Below the decorator of the JSON, the response has
	Referrer-Policy: no-referrer and Cache-Control: private; a handler that sends its own response, like a download,
	gives it HTTP_SIGNED_URL_HEADERS as its headers.

	With an HttpIdempotency it goes above the HttpJson: below it, a response that was kept would be answered before the
	signature is checked, and it is a TypeError. A decorator between them without functools.wraps hides it. Above it, the
	handler gives its HttpResult the HTTP_SIGNED_URL_HEADERS too.

	Args:
		keys: The SignatureKeys.

	Returns:
		The decorator.
	"""
	def decorator (function: Callable) -> Callable:
		@functools.wraps (function)
		def handler (http_receive: int, request: int, *arguments, **values) -> Any:
			result = None

			query = http_signed_query (request)

			valid = (query is not None) and signed_url_verify (
				keys, http_signed_method (request), http_request_get_url_string (request) or "", query
			)

			if (not valid):
				result = http_signed_forbid (http_receive)

			else:
				http_json_starts (function)
				result = function (http_receive, request, *arguments, **values)
				result = http_signed_url_awaited (result) if (inspect.isawaitable (result)) else http_signed_url_result (result)

			return result

		return http_signed_guard (handler)

	return decorator

def http_signed_request (keys: SignatureKeys, margin: int = SIGNATURE_REQUEST_MARGIN) -> Callable:
	"""Returns a decorator of a handler that only runs with a request that has the headers of signed_request_headers ().

	Example:
		@api.post ("/events")
		@http_json
		@http_signed_request (keys)
		def event_create (http_receive, request): ...

	The method, the path, the query, the time and the body are signed. A multipart request is rejected: cerver does not
	keep the raw body of an upload. The same request can be repeated inside the margin.

	With an HttpIdempotency it goes above the HttpJson: below it, a response that was kept would be answered before the
	signature is checked, and it is a TypeError. A decorator between them without functools.wraps hides it.

	Args:
		keys: The SignatureKeys.
		margin: How far the time of the request can be from the one of the server, in seconds.

	Returns:
		The decorator.
	"""
	def decorator (function: Callable) -> Callable:
		@functools.wraps (function)
		def handler (http_receive: int, request: int, *arguments, **values) -> Any:
			result = None

			headers = {
				name: http_request_get_custom_header_string (request, name)
				for name in (SIGNATURE_HEADER_TIME, SIGNATURE_HEADER_KEY, SIGNATURE_HEADER_SIGNATURE)
			}

			query = http_signed_query (request)

			valid = (
				(query is not None) and (not http_request_content_type_is_multi_part (request)) and
				signed_request_verify (
					keys, http_signed_method (request), http_request_get_url_string (request) or "", query,
					string_bytes (http_request_get_body (request)), headers, margin
				)
			)

			if (not valid):
				result = http_signed_forbid (http_receive)

			else:
				http_json_starts (function)
				result = function (http_receive, request, *arguments, **values)

			return result

		return http_signed_guard (handler)

	return decorator
