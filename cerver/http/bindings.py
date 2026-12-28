"""The functions of libcerver that an application is created with; the ones of each request are in cerver.native."""

from ctypes import CFUNCTYPE
from ctypes import c_bool
from ctypes import c_char_p
from ctypes import c_int
from ctypes import c_size_t
from ctypes import c_uint
from ctypes import c_uint8
from ctypes import c_uint16
from ctypes import c_void_p

from json import JSONDecoder
from json import JSONEncoder

from ..lib import lib
from ..lib import lib_function

from ..native import configure
from ..native import load

# the value of CerverHttpTrustedProxies that only takes the networks that were added
TRUSTED_PROXIES_LIST = 1

cerver_init = lib_function (
	"cerver_init", [], None, """Starts the library, once in the process."""
)

cerver_end = lib_function (
	"cerver_end", [], None, """Ends the library, when no cerver is left."""
)

cerver_create_web = lib_function (
	"cerver_create_web", [c_char_p, c_uint16, c_uint16], c_void_p, """Creates a web cerver."""
)

cerver_set_bind_address = lib_function (
	"cerver_set_bind_address", [c_void_p, c_char_p], c_uint, """Sets the address where a cerver listens."""
)

cerver_set_reusable_address_flags = lib_function (
	"cerver_set_reusable_address_flags", [c_void_p, c_bool], None, """Sets SO_REUSEADDR."""
)

cerver_set_io_threads = lib_function (
	"cerver_set_io_threads", [c_void_p, c_uint], None, """Sets the event loops of a cerver."""
)

cerver_set_drain_timeout = lib_function (
	"cerver_set_drain_timeout", [c_void_p, c_uint], None, """Sets the seconds that a stop waits for the requests."""
)

# what an event of a cerver calls, with its data
EventMethod = CFUNCTYPE (c_void_p, c_void_p)

EVENT_STARTED = 1

cerver_event_register = lib_function (
	"cerver_event_register", [c_void_p, c_int, EventMethod, c_void_p, c_void_p, c_bool, c_bool], c_uint8,
	"""Sets what an event of a cerver calls."""
)

cerver_event_data_delete = lib_function (
	"cerver_event_data_delete", [c_void_p], None, """Releases the data of an event, who gets it does it."""
)

cerver_start = lib_function (
	"cerver_start", [c_void_p], c_uint8, """Starts a cerver, returns when it stops."""
)

cerver_shutdown = lib_function (
	"cerver_shutdown", [c_void_p], c_uint8, """Stops accepting connections."""
)

cerver_teardown = lib_function (
	"cerver_teardown", [c_void_p], c_uint8, """Waits for the requests of a cerver and releases it."""
)

cerver_http_get = lib_function (
	"cerver_http_get", [c_void_p], c_void_p, """Returns the HTTP part of a web cerver."""
)

cerver_http_set_max_body_size = lib_function (
	"cerver_http_set_max_body_size", [c_void_p, c_size_t], None, """Sets the biggest body of a request."""
)

cerver_http_set_request_timeout = lib_function (
	"cerver_http_set_request_timeout", [c_void_p, c_uint], None, """Sets the seconds that a request can last."""
)

cerver_http_set_not_found_handler = lib_function (
	"cerver_http_set_not_found_handler", [c_void_p], None, """Answers with 404 what does not have a route."""
)

cerver_http_set_method_not_allowed = lib_function (
	"cerver_http_set_method_not_allowed", [c_void_p, c_bool], None,
	"""Sets whether a route without the method is answered with 405."""
)

cerver_http_set_request_id = lib_function (
	"cerver_http_set_request_id", [c_void_p, c_bool], None, """Sets whether every request has an id."""
)

cerver_http_set_trusted_proxies = lib_function (
	"cerver_http_set_trusted_proxies", [c_void_p, c_int], None, """Sets which peers can tell the address of a client."""
)

cerver_http_add_trusted_proxy = lib_function (
	"cerver_http_add_trusted_proxy", [c_void_p, c_char_p], c_uint8, """Adds a network of trusted proxies."""
)

cerver_http_set_http2 = lib_function (
	"cerver_http_set_http2", [c_void_p, c_bool], c_uint8, """Sets whether a cerver serves HTTP/2 too."""
)

cerver_http_set_health_route = lib_function (
	"cerver_http_set_health_route", [c_void_p, c_char_p], None, """Sets the route that cerver answers while it lives."""
)

cerver_http_set_ready_route = lib_function (
	"cerver_http_set_ready_route", [c_void_p, c_char_p], None, """Sets the route that tells if it takes requests."""
)

cerver_http_group_create = lib_function (
	"cerver_http_group_create", [c_void_p, c_char_p], c_void_p, """Creates a group of routes."""
)

cerver_http_group_route_add = lib_function (
	"cerver_http_group_route_add", [c_void_p, c_int, c_char_p, c_void_p], c_void_p, """Adds a route to a group."""
)

cerver_http_group_root_add = lib_function (
	"cerver_http_group_root_add", [c_void_p, c_int, c_void_p], c_void_p, """Adds the route of the path of a group."""
)

cerver_http_endpoint_set_custom_data = lib_function (
	"cerver_http_endpoint_set_custom_data", [c_void_p, c_void_p, c_void_p], None, """Sets the data of a route."""
)

cerver_http_endpoint_set_pool = lib_function (
	"cerver_http_endpoint_set_pool", [c_void_p, c_char_p], None, """Sets the pool that handles a route."""
)

cerver_http_pool_create_external = lib_function (
	"cerver_http_pool_create_external", [c_void_p, c_char_p], c_void_p,
	"""Creates a pool whose threads are the ones of the application."""
)

cerver_http_pool_delete_external = lib_function (
	"cerver_http_pool_delete_external", [c_void_p], c_uint8,
	"""Releases a pool, after its cerver and its threads ended."""
)

cerver_http_pool_set_queue_size = lib_function (
	"cerver_http_pool_set_queue_size", [c_void_p, c_uint], None, """Sets the requests that can wait in a pool."""
)

cerver_http_pool_set_queue_timeout = lib_function (
	"cerver_http_pool_set_queue_timeout", [c_void_p, c_uint], None,
	"""Sets the seconds that a request waits in a pool."""
)

cerver_set_send_timeout = lib_function (
	"cerver_set_send_timeout", [c_void_p, c_uint], None,
	"""Sets the seconds that a send waits for a client that does not read."""
)

def json_refuse_constant (name: str) -> None:
	"""Refuses what the decoder of Python takes and JSON does not have, like NaN."""
	raise ValueError (f"{name} is not a value of JSON")

load (lib._handle)
configure (
	JSONDecoder (parse_constant=json_refuse_constant).decode,
	JSONEncoder (ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode
)
