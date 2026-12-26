"""The health listener: if the cerver is alive and can take a request, in its own port and thread (since cerver 2.0.2)."""

from ctypes import c_bool, c_char_p, c_uint8, c_uint16, c_void_p

from ...lib import lib_function

__all__ = [
	"HTTP_HEALTH_DEFAULT_ADDRESS", "HTTP_HEALTH_REQUEST_SIZE", "HTTP_HEALTH_TIMEOUT",
	"http_cerver_set_health_listener", "http_cerver_get_health_port", "http_cerver_is_ready"
]

# only the same host, or the same container, can connect to it
HTTP_HEALTH_DEFAULT_ADDRESS = b"127.0.0.1"

# the most bytes of a request, and the most milliseconds that a connection takes
HTTP_HEALTH_REQUEST_SIZE = 1024
HTTP_HEALTH_TIMEOUT = 1000

http_cerver_set_health_listener = lib_function (
	"http_cerver_set_health_listener", [c_void_p, c_char_p, c_uint16], c_uint8,
	"""Sets the address and the port where GET /health and GET /ready are answered, before the cerver starts.

	They are answered by their own thread, also when every handler is busy: /health is always a 200, and /ready is a 200
	or a 503 (http_cerver_is_ready ()). It takes one connection at a time: do not publish its port to the internet. The
	cerver does not start when the port is not available.

	Args:
		http_cerver: The HttpCerver.
		address: A literal IPv4 or IPv6, as bytes, or None for HTTP_HEALTH_DEFAULT_ADDRESS.
		port: The port, 0 to let the kernel choose one (http_cerver_get_health_port ()).

	Returns:
		0 on success, 1 for an address that is not valid or a listener that is already running.
	"""
)

http_cerver_get_health_port = lib_function (
	"http_cerver_get_health_port", [c_void_p], c_uint16,
	"""Returns the port of the health listener.

	Args:
		http_cerver: The HttpCerver.

	Returns:
		The real port once the cerver started and the one that was set before it, 0 without a health listener.
	"""
)

http_cerver_is_ready = lib_function (
	"http_cerver_is_ready", [c_void_p], c_bool,
	"""Returns if a cerver that started can take a request, what /ready answers.

	Args:
		http_cerver: The HttpCerver.

	Returns:
		False while it stops, or when its pool has no place for another connection.
	"""
)
