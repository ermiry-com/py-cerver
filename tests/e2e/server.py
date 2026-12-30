"""The web server of the e2e tier, started by the tests as a subprocess.

cerver_run () runs cerver in a thread and the main thread waits for SIGINT or SIGTERM, so the
signal is handled by python and the cerver stops with cerver_shutdown () and cerver_teardown ();
the process exits 0 only when the start, the shutdown and the teardown succeeded.
"""

import sys
import threading
import time
from ctypes import c_void_p

from cerver import cerver_create_web
from cerver import cerver_run
from cerver import cerver_set_handler_type
from cerver import cerver_set_reusable_address_flags
from cerver import cerver_set_thpool_n_threads
from cerver.http import HTTP_CERVER_DEFAULT_MAX_RESPONSE_HEADERS_SIZE
from cerver.http import HTTP_CONTENT_TYPE_TXT
from cerver.http import HTTP_HEADER_CONTENT_TYPE
from cerver.http import HTTP_MIDDLEWARE_RESULT_CONTINUE
from cerver.http import HTTP_MIDDLEWARE_RESULT_STOP
from cerver.http import HTTP_ROUTE_MODIFIER_MULTI_PART
from cerver.http import REQUEST_METHOD_QUERY
from cerver.http import HTTP_STATUS_BAD_REQUEST
from cerver.http import HTTP_STATUS_FORBIDDEN
from cerver.http import HTTP_STATUS_OK
from cerver.http import HTTP_STATUS_SEE_OTHER
from cerver.http import http_cerver_get
from cerver.http import http_cerver_set_default_uploads_filename_generator
from cerver.http import http_cerver_set_method_not_allowed
from cerver.http import http_cerver_set_not_found_handler
from cerver.http import http_cerver_set_uploads_delete_when_done
from cerver.http import http_cerver_set_uploads_path
from cerver.http import http_multi_part_get_file
from cerver.http import http_request_get_body_json
from cerver.http import http_request_get_header
from cerver.http import http_request_get_param_at_idx
from cerver.http import http_request_multi_parts_iter_get_next
from cerver.http import http_request_multi_parts_iter_start
from cerver.http import http_send_response
from cerver.http import redirect
from cerver.http import HTTP_TRUSTED_PROXIES_PRIVATE
from cerver.http import http_cerver_add_origin_to_whitelist
from cerver.http import http_cerver_set_request_id
from cerver.http import http_cerver_set_trusted_proxies
from cerver.http import http_group_set_cors
from cerver.http import http_group_set_modifier
from cerver.http import http_request_content_type_is_json
from cerver.http import http_request_get_client_ip
from cerver.http import http_request_get_id
from cerver.http import http_request_get_n_files
from cerver.http import http_request_get_n_values
from cerver.http import HTTP_HEADER_SET_COOKIE
from cerver.http import http_response_add_content_length_header
from cerver.http import http_response_add_content_type_header
from cerver.http import http_response_create
from cerver.http import http_response_delete
from cerver.http import http_response_header_add
from cerver.http import http_response_header_add_with_name
from cerver.http import http_response_send
from cerver.http import http_response_get
from cerver.http import http_response_return
from cerver.http import http_response_set_status
from cerver.http import http_response_stream_begin
from cerver.http import http_response_stream_write
from cerver.http import HTTP_CLIENT_STATE_CONNECTED
from cerver.http import http_client_state_to_string
from cerver.http import http_receive_get_client_state
from cerver.http import http_receive_is_client_gone
from cerver.http import HTTP_HEADER_ORIGIN
from cerver.http import http_cerver_set_video_chunk_size
from cerver.http import http_response_add_whitelist_cors_header_from_cerver
from cerver.http import http_response_handle_video
from cerver.http import http_response_send_file
from cerver.http.decorators import HttpGroup

from cerver import files_create_dir

from cerver.http import http_cerver_pool
from cerver.http import http_cerver_set_health_route
from cerver.http import http_cerver_set_ready_route

from handler import handler_type
from handler import keep_alive_configure
from handler import pools

SERVER_NAME = b"pycerver-e2e"
SERVER_THREADS = 4
SERVER_CONNECTION_QUEUE = 16

# the pool of the routes that take long, with CERVER_TEST_POOLS=1
POOL_NAME = "slow"
POOL_THREADS = 2

HEALTH_ROUTE = b"/health"
READY_ROUTE = b"/ready"

# the name that the system has for the thread that runs: cerver names the threads of a thpool after it
THREAD_NAME_PATH = "/proc/thread-self/comm"

UPLOADS_PATH = b"/tmp/pycerver-e2e-uploads"
UPLOADS_MODE = 0o755

BLOCK_HEADER = "X-Block"

UNICODE_TEXT = "ñandú, añejo y café"

# a body bigger than the minimum that is compressed
ITEMS = [{"index": index, "name": "item"} for index in range (1 << 7)]

STREAM_PIECES = [b"first", b"second"]

ALLOWED_ORIGIN = b"http://allowed.com"

# a video of 64 bytes, a range without an end sends 16 of them
VIDEO_PATH = b"/tmp/pycerver-e2e-video.mkv"
DIRECTORY_PATH = b"/tmp"
VIDEO_CONTENT = bytes (range (1 << 6))
VIDEO_CHUNK_SIZE = 1 << 4

REDIRECT_LOCATION = "/api/e2e/next?a=1&b=<2>"

# longer than the 255 bytes of a line and the 127 of a value with a format, the most of an older cerver
LONG_VALUE = "v" * 4096

# more than all the headers of a response
HUGE_LOCATION = "/" + ("h" * HTTP_CERVER_DEFAULT_MAX_RESPONSE_HEADERS_SIZE)

# a header that is repeated and one with a name of the application
COOKIES = [b"session=first; Path=/", b"theme=dark; Path=/"]
TRACE_NAME = b"X-Trace"
TRACE_VALUE = b"abc-123"
COOKIES_BODY = b"cookies"

# the gone handler waits for its client to leave
GONE_WAIT_SECONDS = 4
GONE_POLL_SECONDS = 0.01

gone_lock = threading.Lock ()
gone_found = {"states": list (), "gone": list ()}

def _gone_wait (http_receive) -> int:
	"""Asks for the state of the client until it leaves or the wait ends."""
	deadline = time.monotonic () + GONE_WAIT_SECONDS

	state = http_receive_get_client_state (http_receive)
	while ((state == HTTP_CLIENT_STATE_CONNECTED) and (time.monotonic () < deadline)):
		time.sleep (GONE_POLL_SECONDS)
		state = http_receive_get_client_state (http_receive)

	return state

def _block (http_receive, request):
	"""Stops the requests that carry the block header, any other one continues."""
	result = HTTP_MIDDLEWARE_RESULT_CONTINUE

	# the custom headers are not read here: the test sends it as the Content-Type
	content_type = http_request_get_header (request, HTTP_HEADER_CONTENT_TYPE)
	if (content_type and (content_type.contents.str == BLOCK_HEADER.encode ("utf-8"))):
		http_send_response (http_receive, HTTP_STATUS_FORBIDDEN, {"error": "blocked"})
		result = HTTP_MIDDLEWARE_RESULT_STOP

	return result

def _routes (http_cerver: c_void_p):
	api = HttpGroup.create (http_cerver, "api/e2e")
	api.before (_block)

	@api.get ("json")
	def json_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"text": UNICODE_TEXT})

	@api.get ("text")
	def text_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, UNICODE_TEXT, content_type=HTTP_CONTENT_TYPE_TXT)

	@api.get ("empty")
	def empty_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, None, content_type=HTTP_CONTENT_TYPE_TXT)

	@api.get ("redirect")
	def redirect_handler (http_receive, request):
		redirect (http_receive, HTTP_STATUS_SEE_OTHER, REDIRECT_LOCATION)

	@api.get ("redirect/long")
	def redirect_long_handler (http_receive, request):
		redirect (http_receive, HTTP_STATUS_SEE_OTHER, f"/{LONG_VALUE}")

	@api.get ("redirect/huge")
	def redirect_huge_handler (http_receive, request):
		redirect (http_receive, HTTP_STATUS_SEE_OTHER, HUGE_LOCATION)

	@api.get ("redirect/nul")
	def redirect_nul_handler (http_receive, request):
		redirect (http_receive, HTTP_STATUS_SEE_OTHER, "/next\0other")

	@api.get ("raise")
	def raise_handler (http_receive, request):
		raise RuntimeError ("the handler failed before its response")

	@api.get ("cookies")
	def cookies_handler (http_receive, request):
		response = http_response_create (HTTP_STATUS_OK, COOKIES_BODY, len (COOKIES_BODY))

		http_response_header_add (response, HTTP_HEADER_SET_COOKIE, COOKIES[0])
		http_response_header_add_with_name (response, TRACE_NAME, TRACE_VALUE)
		http_response_header_add (response, HTTP_HEADER_SET_COOKIE, COOKIES[1])
		http_response_add_content_type_header (response, HTTP_CONTENT_TYPE_TXT)
		http_response_add_content_length_header (response, len (COOKIES_BODY))

		http_response_send (response, http_receive)
		http_response_delete (response)

	@api.get ("items/:id<objectid>")
	def item_handler (http_receive, request):
		item = http_request_get_param_at_idx (request, 0).contents.str.decode ("utf-8")
		http_send_response (http_receive, HTTP_STATUS_OK, {"id": item})

	@api.post ("body")
	def body_handler (http_receive, request):
		body = http_request_get_body_json (request)
		if (body is None):
			http_send_response (http_receive, HTTP_STATUS_BAD_REQUEST, {"error": "body"})

		else:
			http_send_response (http_receive, HTTP_STATUS_OK, body)

	@api.post ("upload", modifier=HTTP_ROUTE_MODIFIER_MULTI_PART)
	def upload_handler (http_receive, request):
		files = list ()
		if (http_request_multi_parts_iter_start (request)):
			mpart = http_request_multi_parts_iter_get_next (request)
			while (mpart):
				values = http_multi_part_get_file (mpart)
				if (values):
					files.append (values)

				mpart = http_request_multi_parts_iter_get_next (request)

		http_send_response (http_receive, HTTP_STATUS_OK, {"files": files})

	@api.post ("upload/count", modifier=HTTP_ROUTE_MODIFIER_MULTI_PART)
	def upload_count_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {
			"files": http_request_get_n_files (request),
			"values": http_request_get_n_values (request)
		})

	@api.post ("upload/undeclared")
	def upload_undeclared_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"handled": True})

	forms = HttpGroup.create (http_cerver, "api/forms")
	http_group_set_modifier (forms.group, HTTP_ROUTE_MODIFIER_MULTI_PART)

	@forms.post ("inherited")
	def forms_inherited_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"values": http_request_get_n_values (request)})

	@api.post ("type")
	def type_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"json": http_request_content_type_is_json (request)})

	@api.post ("method")
	def method_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"method": "POST"})

	# a method that the parser accepts since llhttp, with a body
	@api.route (REQUEST_METHOD_QUERY, "query")
	def query_handler (http_receive, request):
		body = http_request_get_body_json (request)
		http_send_response (http_receive, HTTP_STATUS_OK, {"query": body})

	@api.get ("gone")
	def gone_handler (http_receive, request):
		state = _gone_wait (http_receive)

		with gone_lock:
			gone_found["states"].append (http_client_state_to_string (state).decode ("utf-8"))
			gone_found["gone"].append (bool (http_receive_is_client_gone (http_receive)))

		http_send_response (http_receive, HTTP_STATUS_OK, {"state": state})

	@api.get ("gone/found")
	def gone_found_handler (http_receive, request):
		with gone_lock:
			found = {"states": list (gone_found["states"]), "gone": list (gone_found["gone"])}

		http_send_response (http_receive, HTTP_STATUS_OK, found)

	@api.get ("directory/file")
	def directory_file_handler (http_receive, request):
		http_response_send_file (http_receive, HTTP_STATUS_OK, DIRECTORY_PATH)

	@api.get ("directory/video")
	def directory_video_handler (http_receive, request):
		http_response_handle_video (http_receive, DIRECTORY_PATH)

	@api.get ("video")
	def video_handler (http_receive, request):
		http_response_handle_video (http_receive, VIDEO_PATH)

	# the group does not set the CORS, so the only header is the one of the handler
	@api.get ("whitelist")
	def whitelist_handler (http_receive, request):
		origin = http_request_get_header (request, HTTP_HEADER_ORIGIN).contents.str

		response = http_response_create (HTTP_STATUS_OK, None, 0)
		http_response_add_whitelist_cors_header_from_cerver (response, http_cerver, origin)
		http_response_add_content_length_header (response, 0)

		http_response_send (response, http_receive)
		http_response_delete (response)

	_features_routes (http_cerver)

def _features_routes (http_cerver: c_void_p):
	"""The entity tags, the compression, the streams, the request id and the client's address."""
	features = HttpGroup.create (http_cerver, "api/features")
	http_group_set_cors (features.group, True)

	@features.get ("etag", etag=True)
	def etag_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"items": ITEMS})

	@features.get ("compressed", compression=True)
	def compressed_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"items": ITEMS})

	@features.get ("stream")
	def stream_handler (http_receive, request):
		response = http_response_get ()
		http_response_set_status (response, HTTP_STATUS_OK)
		http_response_add_content_type_header (response, HTTP_CONTENT_TYPE_TXT)

		if (not http_response_stream_begin (http_receive, response)):
			for piece in STREAM_PIECES:
				http_response_stream_write (http_receive, piece, len (piece))

		# the stream is ended by cerver
		http_response_return (response)

	@features.get ("client")
	def client_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {
			"id": http_request_get_id (request).decode ("utf-8"),
			"ip": http_request_get_client_ip (request).decode ("utf-8")
		})

def _thread_name () -> str:
	with open (THREAD_NAME_PATH, encoding="utf-8") as file:
		return file.read ().strip ()

def _pools (http_cerver: c_void_p):
	"""A named pool with a route in it, a route in the thpool of the cerver and the routes that cerver answers."""
	http_cerver_pool (http_cerver, POOL_NAME, POOL_THREADS)

	http_cerver_set_health_route (http_cerver, HEALTH_ROUTE)
	http_cerver_set_ready_route (http_cerver, READY_ROUTE)

	group = HttpGroup.create (http_cerver, "api/pools")

	@group.get ("fast")
	def fast_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"thread": _thread_name ()})

	@group.get ("slow", pool=POOL_NAME)
	def slow_handler (http_receive, request):
		http_send_response (http_receive, HTTP_STATUS_OK, {"thread": _thread_name ()})

def main (port: int) -> int:
	files_create_dir (UPLOADS_PATH, UPLOADS_MODE)

	with open (VIDEO_PATH, "wb") as file:
		file.write (VIDEO_CONTENT)

	cerver = cerver_create_web (SERVER_NAME, port, SERVER_CONNECTION_QUEUE)
	cerver_set_handler_type (cerver, handler_type ())
	cerver_set_thpool_n_threads (cerver, SERVER_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	http_cerver = http_cerver_get (cerver)
	keep_alive_configure (http_cerver)
	http_cerver_set_method_not_allowed (http_cerver, True)

	# a route that does not match is a 404, not the catch all of cerver
	http_cerver_set_not_found_handler (http_cerver)
	http_cerver_set_uploads_path (http_cerver, UPLOADS_PATH)
	http_cerver_set_default_uploads_filename_generator (http_cerver)
	http_cerver_set_uploads_delete_when_done (http_cerver, True)

	# the tests connect from 127.0.0.1, like a proxy in a private network
	http_cerver_set_request_id (http_cerver, True)
	http_cerver_set_trusted_proxies (http_cerver, HTTP_TRUSTED_PROXIES_PRIVATE)
	http_cerver_add_origin_to_whitelist (http_cerver, ALLOWED_ORIGIN)

	http_cerver_set_video_chunk_size (http_cerver, VIDEO_CHUNK_SIZE)

	_routes (http_cerver)

	if (pools ()):
		_pools (http_cerver)

	return cerver_run (cerver)

if __name__ == "__main__":
	sys.exit (main (int (sys.argv[1])))
