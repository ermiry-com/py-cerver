"""The limits and the timeouts of the requests of an HTTP cerver."""

from ctypes import c_void_p, c_size_t, c_uint, c_uint64, c_bool, c_int, c_char_p
from typing import TypeAlias

from ...lib import lib_function

__all__ = [
	"HTTP_CERVER_DEFAULT_MAX_BODY_SIZE", "HTTP_CERVER_DEFAULT_MAX_URL_SIZE",
	"HTTP_CERVER_DEFAULT_MAX_HEADER_SIZE", "HTTP_CERVER_DEFAULT_MAX_HEADERS",
	"HTTP_CERVER_DEFAULT_MAX_CUSTOM_HEADER_SIZE",
	"HTTP_CERVER_DEFAULT_MAX_MULTIPART_PARTS", "HTTP_CERVER_DEFAULT_MAX_FILE_SIZE",
	"HTTP_CERVER_DEFAULT_HEADERS_TIMEOUT", "HTTP_CERVER_DEFAULT_REQUEST_TIMEOUT",
	"HTTP_MILLISECONDS_PER_SECOND",
	"HTTP_CERVER_DEFAULT_HEADERS_TIMEOUT_MILLISECONDS", "HTTP_CERVER_DEFAULT_REQUEST_TIMEOUT_MILLISECONDS",
	"HTTP_CERVER_DEFAULT_IDLE_TIMEOUT", "HTTP_CERVER_DEFAULT_IDLE_TIMEOUT_MILLISECONDS",
	"HTTP_CERVER_DEFAULT_HALF_CLOSE_IS_GONE",
	"http_cerver_set_max_body_size", "http_cerver_set_max_url_size",
	"http_cerver_set_max_header_size", "http_cerver_set_max_headers",
	"http_cerver_set_max_custom_header_size",
	"HTTP_CERVER_DEFAULT_MAX_RESPONSE_HEADERS_SIZE", "HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE",
	"http_cerver_set_max_response_headers_size",
	"http_cerver_set_max_multipart_parts", "http_cerver_set_max_file_size",
	"HTTP_PAIRS_DEFAULT_MAX", "http_pairs_set_max", "http_pairs_get_max",
	"http_cerver_set_headers_timeout", "http_cerver_set_request_timeout",
	"http_cerver_set_headers_timeout_milliseconds", "http_cerver_set_request_timeout_milliseconds",
	"http_cerver_set_idle_timeout_milliseconds", "http_cerver_set_send_timeout_milliseconds",
	"http_cerver_set_send_pressure_relief", "http_cerver_get_send_pressure_relief",
	"http_cerver_set_send_pressure_min_rate", "http_cerver_get_send_pressure_min_rate",
	"http_cerver_get_send_pressure_cuts",
	"http_cerver_set_half_close_is_gone",
	"HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT", "HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT_MILLISECONDS",
	"HTTP_CERVER_DEFAULT_KEEP_ALIVE_REQUESTS",
	"http_cerver_set_keep_alive", "http_cerver_set_keep_alive_timeout",
	"http_cerver_set_keep_alive_timeout_milliseconds", "http_cerver_set_keep_alive_requests",
	"HTTP_CERVER_DEFAULT_KEEP_ALIVE_FOLLOW", "HTTP_CERVER_KEEP_ALIVE_FOLLOW_SHORT",
	"http_cerver_set_keep_alive_follow",
	"HTTP_CERVER_DEFAULT_KEEP_ALIVE_POOL_READ", "http_cerver_set_keep_alive_pool_read",
	"HttpParserLenient",
	"HTTP_PARSER_LENIENT_NONE", "HTTP_PARSER_LENIENT_HEADERS", "HTTP_PARSER_LENIENT_CHUNKED_LENGTH",
	"HTTP_PARSER_LENIENT_KEEP_ALIVE", "HTTP_PARSER_LENIENT_TRANSFER_ENCODING", "HTTP_PARSER_LENIENT_VERSION",
	"HTTP_PARSER_LENIENT_DATA_AFTER_CLOSE", "HTTP_PARSER_LENIENT_OPTIONAL_LF_AFTER_CR",
	"HTTP_PARSER_LENIENT_OPTIONAL_CRLF_AFTER_CHUNK", "HTTP_PARSER_LENIENT_OPTIONAL_CR_BEFORE_LF",
	"HTTP_PARSER_LENIENT_SPACES_AFTER_CHUNK_SIZE", "HTTP_PARSER_LENIENT_ALL",
	"http_parser_lenient_to_string", "http_parser_lenient_description", "http_cerver_set_parser_lenient",
	"http_cerver_get_parser_lenient"
]

# a request that exceeds a limit is answered with 413, 414 or 431, 0 disables it,
# except the url and the headers limits, that are always active (0 sets their default)
HTTP_CERVER_DEFAULT_MAX_BODY_SIZE = 1 << 29
HTTP_CERVER_DEFAULT_MAX_URL_SIZE = 1 << 13
HTTP_CERVER_DEFAULT_MAX_HEADER_SIZE = 1 << 16
HTTP_CERVER_DEFAULT_MAX_HEADERS = 1 << 7
HTTP_CERVER_DEFAULT_MAX_CUSTOM_HEADER_SIZE = 1 << 13
HTTP_CERVER_DEFAULT_MAX_RESPONSE_HEADERS_SIZE = 16384
HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE = 1 << 10
HTTP_CERVER_DEFAULT_MAX_MULTIPART_PARTS = 1 << 10
HTTP_CERVER_DEFAULT_MAX_FILE_SIZE = 1 << 29

# the fields of a query and the ones of a form, a request with more in one of them is answered with 400
HTTP_PAIRS_DEFAULT_MAX = 1 << 12

# in secs, a slower request is answered with 408, 0 disables it
HTTP_CERVER_DEFAULT_HEADERS_TIMEOUT = 1 << 4
HTTP_CERVER_DEFAULT_REQUEST_TIMEOUT = 300

HTTP_MILLISECONDS_PER_SECOND = 1000

HTTP_CERVER_DEFAULT_HEADERS_TIMEOUT_MILLISECONDS = HTTP_CERVER_DEFAULT_HEADERS_TIMEOUT * HTTP_MILLISECONDS_PER_SECOND
HTTP_CERVER_DEFAULT_REQUEST_TIMEOUT_MILLISECONDS = HTTP_CERVER_DEFAULT_REQUEST_TIMEOUT * HTTP_MILLISECONDS_PER_SECOND

# in secs, a connection that receives nothing for longer ends (with 408 if its request had started)
HTTP_CERVER_DEFAULT_IDLE_TIMEOUT = 5
HTTP_CERVER_DEFAULT_IDLE_TIMEOUT_MILLISECONDS = HTTP_CERVER_DEFAULT_IDLE_TIMEOUT * HTTP_MILLISECONDS_PER_SECOND

# http_receive_is_client_gone () takes a client that closed its side as gone
HTTP_CERVER_DEFAULT_HALF_CLOSE_IS_GONE = True

# in secs, a connection that is kept and does not send its next request for longer is closed
HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT = 1 << 7
HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT_MILLISECONDS = HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT * HTTP_MILLISECONDS_PER_SECOND

# the requests that a connection handles before it is closed
HTTP_CERVER_DEFAULT_KEEP_ALIVE_REQUESTS = 1 << 10

# in microseconds, the time that the thread of a pool that answered a request looks for the next one
# of its connection: none by default, and a time to start with
HTTP_CERVER_DEFAULT_KEEP_ALIVE_FOLLOW = 0
HTTP_CERVER_KEEP_ALIVE_FOLLOW_SHORT = 1 << 6

# the threads of the pools read the next request of a connection that is kept, without its event loop
HTTP_CERVER_DEFAULT_KEEP_ALIVE_POOL_READ = True

# the lenient flags of the parser (llhttp), all of them disabled by default (the strict mode),
# each one can open the cerver to request smuggling or cache poisoning attacks
HttpParserLenient: TypeAlias = c_int # type: ignore

HTTP_PARSER_LENIENT_NONE = 0
HTTP_PARSER_LENIENT_HEADERS = 0x1
HTTP_PARSER_LENIENT_CHUNKED_LENGTH = 0x2
HTTP_PARSER_LENIENT_KEEP_ALIVE = 0x4
HTTP_PARSER_LENIENT_TRANSFER_ENCODING = 0x8
HTTP_PARSER_LENIENT_VERSION = 0x10
HTTP_PARSER_LENIENT_DATA_AFTER_CLOSE = 0x20
HTTP_PARSER_LENIENT_OPTIONAL_LF_AFTER_CR = 0x40
HTTP_PARSER_LENIENT_OPTIONAL_CRLF_AFTER_CHUNK = 0x80
HTTP_PARSER_LENIENT_OPTIONAL_CR_BEFORE_LF = 0x100
HTTP_PARSER_LENIENT_SPACES_AFTER_CHUNK_SIZE = 0x200
HTTP_PARSER_LENIENT_ALL = 0x3FF

http_parser_lenient_to_string = lib_function (
	"http_parser_lenient_to_string", [HttpParserLenient], c_char_p,
	"""Returns the name of a lenient flag.

	Args:
		lenient: An HTTP_PARSER_LENIENT_* value.

	Returns:
		The name, as bytes, like b"version", b"none" for any other value.
	"""
)

http_parser_lenient_description = lib_function (
	"http_parser_lenient_description", [HttpParserLenient], c_char_p,
	"""Returns what a lenient flag accepts.

	Args:
		lenient: An HTTP_PARSER_LENIENT_* value.

	Returns:
		The description, as bytes.
	"""
)

http_cerver_set_parser_lenient = lib_function (
	"http_cerver_set_parser_lenient", [c_void_p, c_uint], None,
	"""Sets the lenient flags of the parser of every request, a warning is logged for each one.

	Args:
		http_cerver: The HttpCerver.
		lenient: The HTTP_PARSER_LENIENT_* values combined with |, a value outside them is ignored.
	"""
)

http_cerver_get_parser_lenient = lib_function (
	"http_cerver_get_parser_lenient", [c_void_p], c_uint,
	"""Returns the lenient flags of the parser of every request, the ones that http_cerver_set_parser_lenient () kept.

	Args:
		http_cerver: The HttpCerver.

	Returns:
		The HTTP_PARSER_LENIENT_* values combined with |.
	"""
)

http_cerver_set_max_body_size = lib_function (
	"http_cerver_set_max_body_size", [c_void_p, c_size_t], None,
	"""Sets the biggest body of a request (413 after it).

	Args:
		http_cerver: The HttpCerver.
		max_body_size: The size in bytes, 0 disables the limit.
	"""
)

http_cerver_set_max_url_size = lib_function (
	"http_cerver_set_max_url_size", [c_void_p, c_size_t], None,
	"""Sets the longest url of a request (414 after it).

	Args:
		http_cerver: The HttpCerver.
		max_url_size: The size in bytes, 0 sets the default (2^13), the limit is always active.
	"""
)

http_cerver_set_max_header_size = lib_function (
	"http_cerver_set_max_header_size", [c_void_p, c_size_t], None,
	"""Sets the biggest headers of a request, and of each part of a multipart since cerver 2.1b-30 (431 after it).

	Args:
		http_cerver: The HttpCerver.
		max_header_size: The size in bytes, 0 sets the default (2^16), the limit is always active.
	"""
)

http_cerver_set_max_headers = lib_function (
	"http_cerver_set_max_headers", [c_void_p, c_uint], None,
	"""Sets the most headers of a request (431 after them).

	Args:
		http_cerver: The HttpCerver.
		max_headers: The number of headers, 0 disables the limit.
	"""
)

http_cerver_set_max_response_headers_size = lib_function (
	"http_cerver_set_max_response_headers_size", [c_void_p, c_size_t], None,
	"""Sets the most bytes of all the headers of a response, before the cerver starts (since cerver 2.1b-39).

	A header that does not fit is not added. In a process with more than one HTTP cerver, all the responses have the
	limit of the first one that started.

	Args:
		http_cerver: The HttpCerver.
		max_response_headers_size: The size in bytes, at least HTTP_CERVER_MIN_MAX_RESPONSE_HEADERS_SIZE; 0 sets
			HTTP_CERVER_DEFAULT_MAX_RESPONSE_HEADERS_SIZE.
	"""
)

http_cerver_set_max_custom_header_size = lib_function (
	"http_cerver_set_max_custom_header_size", [c_void_p, c_size_t], None,
	"""Sets the biggest value of a header that is not one of the known ones (431 after it).

	The values of a header that is repeated are joined, and the size of all the headers
	is still limited by ``http_cerver_set_max_header_size``.

	Args:
		http_cerver: The HttpCerver.
		max_custom_header_size: The size in bytes, 0 disables the limit.
	"""
)

http_cerver_set_max_multipart_parts = lib_function (
	"http_cerver_set_max_multipart_parts", [c_void_p, c_uint], None,
	"""Sets the most parts of a multipart request (413 after them).

	Args:
		http_cerver: The HttpCerver.
		max_multipart_parts: The number of parts, 0 disables the limit.
	"""
)

http_cerver_set_max_file_size = lib_function (
	"http_cerver_set_max_file_size", [c_void_p, c_size_t], None,
	"""Sets the biggest uploaded file (413 after it).

	Args:
		http_cerver: The HttpCerver.
		max_file_size: The size in bytes, 0 disables the limit.
	"""
)

http_pairs_set_max = lib_function (
	"http_pairs_set_max", [c_size_t], None,
	"""Sets the most fields of the query of a request, and of its form (400 after them, without its handler).

	It is of the whole process, for all of its cervers, and it can be changed while they run.

	Args:
		max: The number of fields, HTTP_PAIRS_DEFAULT_MAX by default, 0 disables the limit.
	"""
)

http_pairs_get_max = lib_function (
	"http_pairs_get_max", [], c_size_t,
	"""Returns the most fields of a query and of a form, 0 without a limit."""
)

http_cerver_set_headers_timeout = lib_function (
	"http_cerver_set_headers_timeout", [c_void_p, c_uint], None,
	"""Sets the seconds to receive the headers of a request (408 after them).

	Args:
		http_cerver: The HttpCerver.
		headers_timeout: The seconds, 0 disables it.
	"""
)

http_cerver_set_request_timeout = lib_function (
	"http_cerver_set_request_timeout", [c_void_p, c_uint], None,
	"""Sets the seconds to receive a complete request (408 after them).

	Args:
		http_cerver: The HttpCerver.
		request_timeout: The seconds, 0 disables it.
	"""
)

http_cerver_set_headers_timeout_milliseconds = lib_function (
	"http_cerver_set_headers_timeout_milliseconds", [c_void_p, c_uint], None,
	"""Sets the milliseconds to receive the headers of a request (408 after them).

	Args:
		http_cerver: The HttpCerver.
		headers_timeout: The milliseconds, 0 disables it.
	"""
)

http_cerver_set_request_timeout_milliseconds = lib_function (
	"http_cerver_set_request_timeout_milliseconds", [c_void_p, c_uint], None,
	"""Sets the milliseconds to receive a complete request (408 after them).

	Args:
		http_cerver: The HttpCerver.
		request_timeout: The milliseconds, 0 disables it.
	"""
)

http_cerver_set_idle_timeout_milliseconds = lib_function (
	"http_cerver_set_idle_timeout_milliseconds", [c_void_p, c_uint], None,
	"""Sets the most milliseconds that a connection waits without receiving anything.

	A request that had started is answered with 408, an empty connection is only closed.

	Args:
		http_cerver: The HttpCerver.
		idle_timeout: The milliseconds, 0 keeps the default.
	"""
)

http_cerver_set_send_timeout_milliseconds = lib_function (
	"http_cerver_set_send_timeout_milliseconds", [c_void_p, c_uint], None,
	"""Sets the most milliseconds that all the sends of a response take together.

	The headers, the body and the files share the deadline, also in a blocking socket with a
	longer SO_SNDTIMEO, so a client that stops reading costs that time in total and not in
	each send; each piece of a stream has its own deadline.

	Args:
		http_cerver: The HttpCerver.
		send_timeout: The milliseconds, 0 (the default) uses the send timeout of the cerver.
	"""
)

http_cerver_set_send_pressure_relief = lib_function (
	"http_cerver_set_send_pressure_relief", [c_void_p, c_bool], None,
	"""Sets if the response of a client that does not read can end before its send timeout, False by default in cerver 2.4.

	It only happens while a request waits for a thread and all the threads of its pool but one wait
	for their clients: then the response whose client takes the least ends, when it takes less than the
	minimum (http_cerver_set_send_pressure_min_rate ()). In HTTP/1.x its connection is reset. In HTTP/2 only
	its stream ends, except without event loops when its thread was writing in the socket: then the whole
	connection ends.

	A client that does read can lose its response too: one that reads less than around 50 KiB per second,
	one that slows down after a fast start, in HTTP/1.x one that stops for some seconds after it, and in
	HTTP/2 one that only tells what it read every few megabytes, also at some hundreds of KiB per second.

	Args:
		http_cerver: The HttpCerver.
		relief: True to end them, False for responses that always have their whole send timeout.
	"""
)

http_cerver_get_send_pressure_relief = lib_function (
	"http_cerver_get_send_pressure_relief", [c_void_p], c_bool,
	"""Returns if the responses can end before their send timeout when their pool has no threads left.

	Args:
		http_cerver: The HttpCerver.
	"""
)

http_cerver_set_send_pressure_min_rate = lib_function (
	"http_cerver_set_send_pressure_min_rate", [c_void_p, c_uint64], None,
	"""Sets the bytes per second that a client has to take to keep its thread in a pool without free ones.

	Args:
		http_cerver: The HttpCerver.
		min_rate: The bytes per second, 0 sets the default again, 8192.
	"""
)

http_cerver_get_send_pressure_min_rate = lib_function (
	"http_cerver_get_send_pressure_min_rate", [c_void_p], c_uint64,
	"""Returns the bytes per second that a client has to take to keep its thread in a pool without free ones.

	Args:
		http_cerver: The HttpCerver.
	"""
)

http_cerver_get_send_pressure_cuts = lib_function (
	"http_cerver_get_send_pressure_cuts", [c_void_p], c_uint64,
	"""Returns how many responses ended before their send timeout to free a thread of their pool.

	Args:
		http_cerver: The HttpCerver.
	"""
)

http_cerver_set_half_close_is_gone = lib_function (
	"http_cerver_set_half_close_is_gone", [c_void_p, c_bool], None,
	"""Sets if http_receive_is_client_gone () takes a client that closed its side as gone.

	A client that uses a half-close to end its request still waits for the response.

	Args:
		http_cerver: The HttpCerver.
		half_close_is_gone: True by default.
	"""
)

http_cerver_set_keep_alive = lib_function (
	"http_cerver_set_keep_alive", [c_void_p, c_bool], None,
	"""Sets whether the connections of a cerver are kept between requests.

	Without this call a cerver with CERVER_HANDLER_TYPE_EVENTS keeps them and one with another
	handler type closes each connection after its response. With threads the thread that handled
	a request stays with its connection, so a cerver keeps one idle connection for each thread
	(a warning is logged when it starts).

	A response says "Connection: close" when its connection is closed after it; a connection is
	not kept for an HTTP/1.0 client that did not ask for it, after a request that cerver rejected,
	after a response without its length, and when the cerver stops.

	Args:
		http_cerver: The HttpCerver.
		keep_alive: True to keep the connections, False to close each one after its response.
	"""
)

http_cerver_set_keep_alive_timeout = lib_function (
	"http_cerver_set_keep_alive_timeout", [c_void_p, c_uint], None,
	"""Sets the seconds that a connection that is kept waits for its next request, then it is closed.

	Behind a proxy it has to be longer than the time that the proxy keeps its upstream connections
	(keepalive_timeout, 60 secs in nginx), so the proxy always closes an idle connection first.

	Args:
		http_cerver: The HttpCerver.
		keep_alive_timeout: The seconds, 0 keeps the default (HTTP_CERVER_DEFAULT_KEEP_ALIVE_TIMEOUT).
	"""
)

http_cerver_set_keep_alive_timeout_milliseconds = lib_function (
	"http_cerver_set_keep_alive_timeout_milliseconds", [c_void_p, c_uint], None,
	"""Sets the milliseconds that a connection that is kept waits for its next request.

	Args:
		http_cerver: The HttpCerver.
		keep_alive_timeout: The milliseconds, 0 keeps the default.
	"""
)

http_cerver_set_keep_alive_requests = lib_function (
	"http_cerver_set_keep_alive_requests", [c_void_p, c_uint], None,
	"""Sets the requests that a connection handles: the response of the last one says "Connection: close".

	Behind a proxy it has to be more than the requests that the proxy sends through an upstream
	connection (keepalive_requests, 1000 in nginx).

	Args:
		http_cerver: The HttpCerver.
		keep_alive_requests: The requests, 0 disables the limit.
	"""
)

http_cerver_set_keep_alive_follow = lib_function (
	"http_cerver_set_keep_alive_follow", [c_void_p, c_uint], None,
	"""Sets the microseconds that the thread of a pool that answered a request of a connection that is kept
	looks for its next request, to handle it by itself (only with event loops).

	The thread looks for it without sleeping, and never while another request waits for a thread of its
	pool: it pays when the clients send their next request at once and the cerver has threads and
	processors without work.

	Args:
		http_cerver: The HttpCerver.
		microseconds: The time (HTTP_CERVER_KEEP_ALIVE_FOLLOW_SHORT to start with), 0 disables it: the default.
	"""
)

http_cerver_set_keep_alive_pool_read = lib_function (
	"http_cerver_set_keep_alive_pool_read", [c_void_p, c_bool], None,
	"""Sets whether the threads of the pools read the next request of a connection that is kept (only with
	event loops).

	With it a thread of the pool of the request before it reads, parses and handles the next request of an idle
	connection, without its event loop; the loop still reads it when that pool has no place for it or the cerver
	rejects its requests.

	Args:
		http_cerver: The HttpCerver.
		pool_read: True for the threads of the pools to read it (HTTP_CERVER_DEFAULT_KEEP_ALIVE_POOL_READ),
			False for the event loop to read every request.
	"""
)
