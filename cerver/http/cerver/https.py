"""How a web cerver moves its clients to https: a listener that redirects and HSTS (since cerver 2.1b-30).

A cerver with TLS in one listener and none in another redirects the second one with
http_cerver_set_https_redirect (), and http_cerver_set_hsts () tells the browsers to only use https.
"""

from ctypes import c_void_p, c_char_p, c_bool, c_uint8, c_uint16, c_uint32

from ...lib import lib_function

__all__ = [
	"HTTP_HTTPS_PORT", "HTTP_HSTS_PRELOAD_MAX_AGE",
	"http_cerver_set_https_redirect", "http_cerver_set_hsts"
]

# the port of https, that the urls do not write
HTTP_HTTPS_PORT = 443

# the smallest max age that the preload lists of the browsers take: a year, in seconds
HTTP_HSTS_PRELOAD_MAX_AGE = 31536000

http_cerver_set_https_redirect = lib_function (
	"http_cerver_set_https_redirect", [c_void_p, c_uint32, c_char_p, c_uint16], c_uint8,
	"""Makes a listener without TLS answer every request with a 308 to https, with its path and its query.

	The request is answered with its headers, before its route, its authentication and its body. The health and
	the ready routes are still answered in the listener. The host is always the one that is set here, never the
	Host of the request. The cerver does not start when the listener uses TLS.

	Args:
		http_cerver: The HttpCerver of a cerver that has not started.
		listener_id: The listener, CERVER_LISTENER_MAIN or an id of listener_add ().
		host: The name, the IPv4 or the IPv6 between brackets of the urls, as bytes.
		port: The port of the urls, 0 or HTTP_HTTPS_PORT are not written.

	Returns:
		0 on success, 1 for a host that is not valid, a listener that does not exist or a cerver that is running.
	"""
)

http_cerver_set_hsts = lib_function (
	"http_cerver_set_hsts", [c_void_p, c_uint32, c_bool, c_bool], c_uint8,
	"""Adds Strict-Transport-Security to the responses that are sent over TLS, it is off by default.

	The browsers that receive it only use https with the host until its max age ends, and there is no way back
	before it for the ones that do not visit it again: start with a short one. A response that already has the
	header keeps its own.

	Args:
		http_cerver: The HttpCerver of a cerver that has not started.
		max_age: The seconds, 0 tells the browsers to forget it.
		include_subdomains: True to include every subdomain of the host.
		preload: True to accept the preload lists of the browsers, it needs the subdomains and at least
			HTTP_HSTS_PRELOAD_MAX_AGE.

	Returns:
		0 on success, 1 for a preload without what it needs or a cerver that is running.
	"""
)
