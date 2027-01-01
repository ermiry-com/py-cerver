"""The routes tree: groups of endpoints with settings that their endpoints inherit."""

from ctypes import create_string_buffer
from ctypes import c_void_p, c_int, c_char_p, c_bool, c_size_t, c_uint8, c_uint32
from typing import TypeAlias

from ..lib import lib_function, lib_c_string, lib_text

from ..types.string import StringPointer

from .requests.methods import HttpRequestMethod
from .routes import HttpRouteModifier, HttpRouteAuthType

__all__ = [
	"HTTP_TREE_DEFAULT_MAX_PARAMS", "HTTP_TREE_ERROR_SIZE", "HTTP_POOL_NAME_SIZE",
	"HttpTrailingSlash",
	"HTTP_TRAILING_SLASH_NONE", "HTTP_TRAILING_SLASH_TOLERANT",
	"HTTP_TRAILING_SLASH_STRICT", "HTTP_TRAILING_SLASH_REDIRECT",
	"http_trailing_slash_to_string", "http_trailing_slash_description",
	"http_cerver_group_create", "http_group_create", "http_group_get_prefix",
	"http_group_route_add", "http_group_root_add",
	"http_group_get", "http_group_post", "http_group_put", "http_group_patch", "http_group_delete_route",
	"http_group_set_modifier", "http_group_set_auth", "http_group_set_decode_data",
	"http_group_set_decode_data_into_json", "http_group_set_authentication_handler",
	"http_group_set_authentication_with_body", "http_group_set_custom_data",
	"http_group_set_max_body_size", "http_group_set_body_streaming", "http_group_set_cors", "http_group_set_etag",
	"http_group_set_timeout", "http_group_set_timeout_answer",
	"http_group_set_priority",
	"http_group_set_compression", "http_group_set_pool", "http_group_set_listener", "http_group_set_limiter",
	"http_group_add_before", "http_group_add_after",
	"http_endpoint_get_path", "http_endpoint_get_method",
	"http_endpoint_set_modifier", "http_endpoint_set_auth", "http_endpoint_set_decode_data",
	"http_endpoint_set_decode_data_into_json", "http_endpoint_set_authentication_handler",
	"http_endpoint_set_authentication_with_body", "http_endpoint_set_custom_data",
	"http_endpoint_get_custom_data", "http_endpoint_set_max_body_size", "http_endpoint_set_body_streaming",
	"http_endpoint_set_timeout", "http_endpoint_set_timeout_answer",
	"http_endpoint_set_priority",
	"http_endpoint_set_cors",
	"http_endpoint_set_etag", "http_endpoint_set_compression", "http_endpoint_set_pool", "http_endpoint_set_limiter",
	"http_endpoint_add_before", "http_endpoint_add_after",
	"http_tree_path_validate", "http_tree_print", "http_tree_get_n_endpoints",
	"http_tree_path_error",
	"HttpClientCertificate", "HTTP_CLIENT_CERTIFICATE_NONE", "HTTP_CLIENT_CERTIFICATE_REQUIRED",
	"http_group_set_client_certificate", "http_endpoint_set_client_certificate"
]

HTTP_TREE_DEFAULT_MAX_PARAMS = 16
HTTP_TREE_ERROR_SIZE = 256

# what an endpoint asks of the certificate of the client (mTLS), since cerver 2.1b-22
HttpClientCertificate: TypeAlias = c_int # type: ignore

HTTP_CLIENT_CERTIFICATE_NONE = 0
HTTP_CLIENT_CERTIFICATE_REQUIRED = 1

# the size of the name of a pool of threads, with its end
HTTP_POOL_NAME_SIZE = 32

HttpTrailingSlash: TypeAlias = c_int # type: ignore

HTTP_TRAILING_SLASH_NONE = 0
HTTP_TRAILING_SLASH_TOLERANT = 1
HTTP_TRAILING_SLASH_STRICT = 2
HTTP_TRAILING_SLASH_REDIRECT = 3

http_trailing_slash_to_string = lib_function (
	"http_trailing_slash_to_string", [HttpTrailingSlash], c_char_p,
	"""Returns the name of a trailing slash policy.

	Args:
		trailing_slash: An HTTP_TRAILING_SLASH_* value.

	Returns:
		The name, as bytes.
	"""
)

http_trailing_slash_description = lib_function (
	"http_trailing_slash_description", [HttpTrailingSlash], c_char_p,
	"""Returns the description of a trailing slash policy.

	Args:
		trailing_slash: An HTTP_TRAILING_SLASH_* value.

	Returns:
		The description, as bytes.
	"""
)

# groups
http_cerver_group_create = lib_function (
	"http_cerver_group_create", [c_void_p, c_char_p], c_void_p,
	"""Creates a top level group of an HTTP cerver.

	Args:
		http_cerver: The HttpCerver.
		prefix: The prefix of its paths, as bytes, None, b"" or b"/" for the root.

	Returns:
		The HttpGroup, None on error (the error is kept and the cerver does not start).
	"""
)

http_group_create = lib_function (
	"http_group_create", [c_void_p, c_char_p], c_void_p,
	"""Creates a group inside another one.

	Args:
		parent: The HttpGroup.
		prefix: The prefix relative to the parent, as bytes.

	Returns:
		The HttpGroup, None on error.
	"""
)

http_group_get_prefix = lib_function (
	"http_group_get_prefix", [c_void_p], StringPointer,
	"""Returns the complete prefix of a group.

	Args:
		group: The HttpGroup.

	Returns:
		A StringPointer.
	"""
)

http_group_route_add = lib_function (
	"http_group_route_add", [c_void_p, HttpRequestMethod, c_char_p, c_void_p], c_void_p,
	"""Adds an endpoint to a group.

	The path is relative to the group: ":name" is a param, ":name<validator>" a param with a
	validator and "*name" (only in the last segment) matches the rest of the path.

	Args:
		group: The HttpGroup.
		method: A REQUEST_METHOD_* value.
		path: The path, as bytes.
		handler: An HttpHandler kept by the caller.

	Returns:
		The HttpEndpoint, None on error (the error is kept and the cerver does not start).
	"""
)

http_group_root_add = lib_function (
	"http_group_root_add", [c_void_p, HttpRequestMethod, c_void_p], c_void_p,
	"""Adds the endpoint of a method in the path of the group itself, like GET /api/users.

	Args:
		group: The HttpGroup.
		method: A REQUEST_METHOD_* value.
		handler: An HttpHandler kept by the caller.

	Returns:
		The HttpEndpoint, None on error.
	"""
)

http_group_get = lib_function (
	"http_group_get", [c_void_p, c_char_p, c_void_p], c_void_p,
	"""Adds a GET endpoint to a group.

	Args:
		group: The HttpGroup.
		path: The path relative to the group, as bytes.
		handler: An HttpHandler kept by the caller.

	Returns:
		The HttpEndpoint, None on error.
	"""
)

http_group_post = lib_function (
	"http_group_post", [c_void_p, c_char_p, c_void_p], c_void_p,
	"""Adds a POST endpoint to a group.

	Args:
		group: The HttpGroup.
		path: The path relative to the group, as bytes.
		handler: An HttpHandler kept by the caller.

	Returns:
		The HttpEndpoint, None on error.
	"""
)

http_group_put = lib_function (
	"http_group_put", [c_void_p, c_char_p, c_void_p], c_void_p,
	"""Adds a PUT endpoint to a group.

	Args:
		group: The HttpGroup.
		path: The path relative to the group, as bytes.
		handler: An HttpHandler kept by the caller.

	Returns:
		The HttpEndpoint, None on error.
	"""
)

http_group_patch = lib_function (
	"http_group_patch", [c_void_p, c_char_p, c_void_p], c_void_p,
	"""Adds a PATCH endpoint to a group.

	Args:
		group: The HttpGroup.
		path: The path relative to the group, as bytes.
		handler: An HttpHandler kept by the caller.

	Returns:
		The HttpEndpoint, None on error.
	"""
)

http_group_delete_route = lib_function (
	"http_group_delete_route", [c_void_p, c_char_p, c_void_p], c_void_p,
	"""Adds a DELETE endpoint to a group.

	Args:
		group: The HttpGroup.
		path: The path relative to the group, as bytes.
		handler: An HttpHandler kept by the caller.

	Returns:
		The HttpEndpoint, None on error.
	"""
)

http_group_set_modifier = lib_function (
	"http_group_set_modifier", [c_void_p, HttpRouteModifier], None,
	"""Sets the modifier that the endpoints of a group inherit.

	Args:
		group: The HttpGroup.
		modifier: An HTTP_ROUTE_MODIFIER_* value.
	"""
)

http_group_set_auth = lib_function (
	"http_group_set_auth", [c_void_p, HttpRouteAuthType], None,
	"""Sets the auth type that the endpoints of a group inherit.

	Args:
		group: The HttpGroup.
		auth_type: An HTTP_ROUTE_AUTH_TYPE_* value.
	"""
)

http_group_set_decode_data = lib_function (
	"http_group_set_decode_data", [c_void_p, c_void_p, c_void_p], None,
	"""Sets how the bearer endpoints of a group create the decoded data of the JWT.

	With event loops it can run in an I/O thread, that reads no other connection until it returns: it must not wait.

	Args:
		group: The HttpGroup.
		decode_data: An HttpDecodeData kept by the caller.
		delete_decoded_data: An HttpDeleteDecoded kept by the caller, or None.
	"""
)

http_group_set_decode_data_into_json = lib_function (
	"http_group_set_decode_data_into_json", [c_void_p], None,
	"""Makes the bearer endpoints of a group decode the values of the JWT into a JSON string.

	Args:
		group: The HttpGroup.
	"""
)

http_group_set_authentication_handler = lib_function (
	"http_group_set_authentication_handler", [c_void_p, c_void_p], None,
	"""Sets the authentication handler that the custom endpoints of a group inherit.

	Args:
		group: The HttpGroup.
		authentication_handler: An HttpAuthenticationHandler kept by the caller, or the
			address of a C function.
	"""
)

http_group_set_authentication_with_body = lib_function (
	"http_group_set_authentication_with_body", [c_void_p, c_bool], None,
	"""Authenticates the requests of the endpoints of a group after their body was received.

	Args:
		group: The HttpGroup.
		authentication_with_body: True when the authentication handler needs the body.
	"""
)

http_group_set_custom_data = lib_function (
	"http_group_set_custom_data", [c_void_p, c_void_p, c_void_p], None,
	"""Sets the custom data that the endpoints of a group inherit, the group owns it.

	A different custom data releases the one that the group had (cerver 2.1b-18).

	Args:
		group: The HttpGroup.
		custom_data: The data.
		delete_custom_data: A RouteDeleteCustom kept by the caller, the address of a C
			function, or None to never release it.
	"""
)

http_group_set_max_body_size = lib_function (
	"http_group_set_max_body_size", [c_void_p, c_size_t], None,
	"""Sets the biggest body that the endpoints of a group accept (413 after it).

	Args:
		group: The HttpGroup.
		max_body_size: The size in bytes.
	"""
)

http_group_set_timeout = lib_function (
	"http_group_set_timeout", [c_void_p, c_uint32], None,
	"""Sets the time of the requests that the endpoints of a group inherit, like http_endpoint_set_timeout ().

	Args:
		group: The HttpGroup.
		milliseconds: The milliseconds, 0 for no time.
	"""
)

http_group_set_timeout_answer = lib_function (
	"http_group_set_timeout_answer", [c_void_p, c_bool], None,
	"""Sets whether the endpoints of a group answer the requests whose time ended, like
	http_endpoint_set_timeout_answer ().

	Args:
		group: The HttpGroup.
		answer: True to answer them.
	"""
)

http_group_set_body_streaming = lib_function (
	"http_group_set_body_streaming", [c_void_p, c_bool], None,
	"""Sets whether the handlers of the endpoints of a group read the body of their requests by pieces.

	The handler runs when the headers are complete and reads the body with http_request_body_stream () while it
	arrives, up to the max body size. An event loop also does it for the requests of HTTP/1.1 since cerver 2.1b-34,
	the versions before it gave them their body whole.

	The request does not have a body in memory: http_request_get_body () returns NULL, and its JSON, its form and its
	multi-parts are not parsed. A multi-part request needs HTTP_ROUTE_MODIFIER_MULTI_PART also here, without it it is
	answered with 415. The timeout is the one of each read, not of the whole body: a client that is slow keeps
	a thread while it sends, a handler that needs a total time measures it between the pieces. With event loops, the
	endpoints with slow uploads go in a pool of their own (http_cerver_pool_create ()).

	The authentication runs before the body arrives, also when it asks for the body. A connection of HTTP/1.1 is closed
	after the response of a handler that did not read the body to its end.

	Args:
		group: The HttpGroup.
		streaming: True to read the body by pieces.
	"""
)

http_group_set_priority = lib_function (
	"http_group_set_priority", [c_void_p, c_uint8, c_bool], None,
	"""Sets the priority that the endpoints of a group inherit, like http_endpoint_set_priority ().

	It is used in the connections of HTTP/2 (RFC 9218, cerver 2.1b-33).

	Args:
		group: The HttpGroup.
		urgency: The urgency, from 0, the most urgent one, to 7; another value is not set.
		incremental: True when the client uses the response as it arrives, like a video or an image.
	"""
)

http_group_set_cors = lib_function (
	"http_group_set_cors", [c_void_p, c_bool], None,
	"""Adds Access-Control-Allow-Origin (from the whitelist) to the responses of the endpoints of a group.

	Args:
		group: The HttpGroup.
		cors: True to add it.
	"""
)

http_group_set_etag = lib_function (
	"http_group_set_etag", [c_void_p, c_bool], None,
	"""Adds a strong ETag to the responses of the endpoints of a group, and answers 304 when it matches.

	Args:
		group: The HttpGroup.
		etag: True to add it.
	"""
)

http_group_set_compression = lib_function (
	"http_group_set_compression", [c_void_p, c_bool], None,
	"""Compresses with gzip the responses of the endpoints of a group when the client accepts it.

	Args:
		group: The HttpGroup.
		compression: True to compress them.
	"""
)

http_group_set_pool = lib_function (
	"http_group_set_pool", [c_void_p, c_char_p], None,
	"""Sets the pool of threads that handles the requests of the endpoints of a group (http_cerver_pool_create ()),
	with CERVER_HANDLER_TYPE_EVENTS.

	A name that no pool of the cerver has is an error of the routes and the cerver does not start.

	Args:
		group: The HttpGroup.
		name: The name of the pool as bytes; None or b"default" for the thpool of the cerver.
	"""
)

http_group_set_listener = lib_function (
	"http_group_set_listener", [c_void_p, c_uint32], None,
	"""Serves the endpoints of a group and of its subgroups only in one listener of the cerver.

	In any other listener the routes do not exist: a param or a wildcard that also matches the path is used,
	and without one the request is answered with 404 (405 with http_cerver_set_method_not_allowed () when the listener
	serves other methods of the path). The cerver does not start if the listener does not exist.

	The static paths and the routes of the first routes API are served in every listener. The admin routes are served
	in the listener of the first top level group, but in every one when there are routes of the first routes API.

	Args:
		group: The HttpGroup.
		listener_id: The id that cerver_listener_add () set, or CERVER_LISTENER_MAIN.
	"""
)

http_group_set_limiter = lib_function (
	"http_group_set_limiter", [c_void_p, c_void_p], None,
	"""Sets the limiter of the endpoints of a group and of its subgroups (since cerver 2.1b-40), it is checked after the one of the cerver.

	A subgroup or an endpoint with its own limiter uses that one instead of this one.

	Args:
		group: The HttpGroup.
		limiter: An HttpLimiter of the same cerver (http_cerver_limiter_create ()), or None.
	"""
)

http_group_add_before = lib_function (
	"http_group_add_before", [c_void_p, c_void_p], c_uint8,
	"""Adds a middleware that runs before the handlers of the endpoints of a group.

	Args:
		group: The HttpGroup.
		middleware: An HttpBeforeMiddleware kept by the caller.

	Returns:
		0 on success, 1 on error.
	"""
)

http_group_add_after = lib_function (
	"http_group_add_after", [c_void_p, c_void_p], c_uint8,
	"""Adds a middleware that runs after the handlers of the endpoints of a group.

	Args:
		group: The HttpGroup.
		middleware: An HttpAfterMiddleware kept by the caller.

	Returns:
		0 on success, 1 on error.
	"""
)

# endpoints
http_endpoint_get_path = lib_function (
	"http_endpoint_get_path", [c_void_p], StringPointer,
	"""Returns the complete path of an endpoint.

	Args:
		endpoint: The HttpEndpoint.

	Returns:
		A StringPointer.
	"""
)

http_endpoint_get_method = lib_function (
	"http_endpoint_get_method", [c_void_p], HttpRequestMethod,
	"""Returns the method of an endpoint.

	Args:
		endpoint: The HttpEndpoint.

	Returns:
		A REQUEST_METHOD_* value.
	"""
)

http_endpoint_set_modifier = lib_function (
	"http_endpoint_set_modifier", [c_void_p, HttpRouteModifier], None,
	"""Sets the modifier of an endpoint.

	A multi-part request to an endpoint without HTTP_ROUTE_MODIFIER_MULTI_PART is answered with 415, also
	a form that only has values, and its handler does not run (cerver 2.1b-37).

	Args:
		endpoint: The HttpEndpoint.
		modifier: An HTTP_ROUTE_MODIFIER_* value.
	"""
)

http_endpoint_set_auth = lib_function (
	"http_endpoint_set_auth", [c_void_p, HttpRouteAuthType], None,
	"""Sets the auth type of an endpoint.

	Args:
		endpoint: The HttpEndpoint.
		auth_type: An HTTP_ROUTE_AUTH_TYPE_* value.
	"""
)

http_endpoint_set_decode_data = lib_function (
	"http_endpoint_set_decode_data", [c_void_p, c_void_p, c_void_p], None,
	"""Sets how a bearer endpoint creates the decoded data of the JWT.

	With event loops it can run in an I/O thread, that reads no other connection until it returns: it must not wait.

	Args:
		endpoint: The HttpEndpoint.
		decode_data: An HttpDecodeData kept by the caller.
		delete_decoded_data: An HttpDeleteDecoded kept by the caller, or None.
	"""
)

http_endpoint_set_decode_data_into_json = lib_function (
	"http_endpoint_set_decode_data_into_json", [c_void_p], None,
	"""Makes a bearer endpoint decode the values of the JWT into a JSON string.

	Args:
		endpoint: The HttpEndpoint.
	"""
)

http_endpoint_set_authentication_handler = lib_function (
	"http_endpoint_set_authentication_handler", [c_void_p, c_void_p], None,
	"""Sets the authentication handler of a custom endpoint.

	Args:
		endpoint: The HttpEndpoint.
		authentication_handler: An HttpAuthenticationHandler kept by the caller, or the
			address of a C function.
	"""
)

http_endpoint_set_authentication_with_body = lib_function (
	"http_endpoint_set_authentication_with_body", [c_void_p, c_bool], None,
	"""Authenticates the requests of an endpoint after their body was received.

	Args:
		endpoint: The HttpEndpoint.
		authentication_with_body: True when the authentication handler needs the body.
	"""
)

http_endpoint_set_custom_data = lib_function (
	"http_endpoint_set_custom_data", [c_void_p, c_void_p, c_void_p], None,
	"""Sets the custom data of an endpoint, the endpoint owns it.

	A different custom data releases the one that the endpoint had (cerver 2.1b-18).

	Args:
		endpoint: The HttpEndpoint.
		custom_data: The data.
		delete_custom_data: A RouteDeleteCustom kept by the caller, the address of a C
			function, or None to never release it.
	"""
)

http_endpoint_get_custom_data = lib_function (
	"http_endpoint_get_custom_data", [c_void_p], c_void_p,
	"""Returns the custom data of an endpoint or the one that it inherits from its groups.

	Args:
		endpoint: The HttpEndpoint.

	Returns:
		The data, None if it has none.
	"""
)

http_endpoint_set_max_body_size = lib_function (
	"http_endpoint_set_max_body_size", [c_void_p, c_size_t], None,
	"""Sets the biggest body that an endpoint accepts (413 after it).

	Args:
		endpoint: The HttpEndpoint.
		max_body_size: The size in bytes.
	"""
)

http_endpoint_set_timeout = lib_function (
	"http_endpoint_set_timeout", [c_void_p, c_uint32], None,
	"""Sets the time of the requests of an endpoint: the milliseconds from the last byte of a request until its response
	starts, with what it waits for a thread.

	A request whose time ended while it waited for a thread is answered with 503 (with Retry-After), and its handler does
	not run. A handler that runs is never interrupted: it asks for what it has left with http_receive_time_left (), and
	gives only that time to a database or to another service; an async one can await with http_in_time ().

	With CERVER_HANDLER_TYPE_THREADS a request does not wait for a thread after its last byte: its time is only what
	http_receive_time_left () returns.

	Args:
		endpoint: The HttpEndpoint.
		milliseconds: The milliseconds, 0 (the default) for no time.
	"""
)

http_endpoint_set_timeout_answer = lib_function (
	"http_endpoint_set_timeout_answer", [c_void_p, c_bool], None,
	"""Sets whether the client of a request gets a 503 when its time ends (http_endpoint_set_timeout ()), also while its
	middlewares or its handler run.

	The handler is not interrupted: it keeps its thread until it returns, and what it sends after the time ended is
	discarded, with an error for who sends it. A response that already started is not cut. With every thread held by a
	handler that does not return, the next requests wait like before: it answers the clients, it does not free the threads.

	It works with CERVER_HANDLER_TYPE_EVENTS, and not for a WebSocket nor for a body that is read by pieces. The connection
	is closed after it with HTTP/1.1, and goes on with HTTP/2. The event loop looks at the time every 256 milliseconds. A
	response that is deferred before the time ends, like the one of an async handler, leaves this time: http_in_time ()
	is for them. A handler can not open live events in an endpoint with it.

	Each request costs more of its event loop, also the ones that end in time: it is for the routes that can take long.

	Args:
		endpoint: The HttpEndpoint.
		answer: True to answer it, False by default.
	"""
)

http_endpoint_set_body_streaming = lib_function (
	"http_endpoint_set_body_streaming", [c_void_p, c_bool], None,
	"""Sets whether the handler of an endpoint reads the body of its requests by pieces.

	The handler runs when the headers are complete and reads the body with http_request_body_stream () while it
	arrives, up to the max body size. An event loop also does it for the requests of HTTP/1.1 since cerver 2.1b-34,
	the versions before it gave them their body whole.

	The request does not have a body in memory: http_request_get_body () returns NULL, and its JSON, its form and its
	multi-parts are not parsed. A multi-part request needs HTTP_ROUTE_MODIFIER_MULTI_PART also here, without it it is
	answered with 415. The timeout is the one of each read, not of the whole body: a client that is slow keeps
	a thread while it sends, a handler that needs a total time measures it between the pieces. With event loops, the
	endpoints with slow uploads go in a pool of their own (http_cerver_pool_create ()).

	The authentication runs before the body arrives, also when it asks for the body. A connection of HTTP/1.1 is closed
	after the response of a handler that did not read the body to its end.

	Args:
		endpoint: The HttpEndpoint.
		streaming: True to read the body by pieces.
	"""
)

http_endpoint_set_priority = lib_function (
	"http_endpoint_set_priority", [c_void_p, c_uint8, c_bool], None,
	"""Sets the priority of the responses of an endpoint in a connection of HTTP/2 (RFC 9218, cerver 2.1b-33).

	It is used instead of the one that the client asked for, and http_response_set_priority () changes it in one
	response.

	Args:
		endpoint: The HttpEndpoint.
		urgency: The urgency, from 0, the most urgent one, to 7; another value is not set.
		incremental: True when the client uses the response as it arrives, like a video or an image.
	"""
)

http_endpoint_set_cors = lib_function (
	"http_endpoint_set_cors", [c_void_p, c_bool], None,
	"""Adds Access-Control-Allow-Origin (from the whitelist) to the responses of an endpoint.

	Args:
		endpoint: The HttpEndpoint.
		cors: True to add it.
	"""
)

http_endpoint_set_etag = lib_function (
	"http_endpoint_set_etag", [c_void_p, c_bool], None,
	"""Adds a strong ETag to the responses of an endpoint, and answers 304 when it matches.

	Args:
		endpoint: The HttpEndpoint.
		etag: True to add it.
	"""
)

http_endpoint_set_compression = lib_function (
	"http_endpoint_set_compression", [c_void_p, c_bool], None,
	"""Compresses with gzip the responses of an endpoint when the client accepts it.

	Args:
		endpoint: The HttpEndpoint.
		compression: True to compress them.
	"""
)

http_endpoint_set_client_certificate = lib_function (
	"http_endpoint_set_client_certificate", [c_void_p, HttpClientCertificate], None,
	"""Sets what an endpoint asks of the certificate of the client: HTTP_CLIENT_CERTIFICATE_REQUIRED answers
	403 without one that verified (the cerver asks for it with TLS_CLIENT_VERIFY_OPTIONAL).

	Args:
		endpoint: The HttpEndpoint.
		certificate: An HTTP_CLIENT_CERTIFICATE_* value.
	"""
)

http_group_set_client_certificate = lib_function (
	"http_group_set_client_certificate", [c_void_p, HttpClientCertificate], None,
	"""Sets what the endpoints of a group ask of the certificate of the client.

	Args:
		group: The HttpGroup.
		certificate: An HTTP_CLIENT_CERTIFICATE_* value.
	"""
)

http_endpoint_set_pool = lib_function (
	"http_endpoint_set_pool", [c_void_p, c_char_p], None,
	"""Sets the pool of threads that handles the requests of an endpoint (http_cerver_pool_create ()), with
	CERVER_HANDLER_TYPE_EVENTS: its handler, its middlewares and its custom authentication run there.

	A name that no pool of the cerver has is an error of the routes and the cerver does not start.

	Args:
		endpoint: The HttpEndpoint.
		name: The name of the pool as bytes; None or b"default" for the thpool of the cerver.
	"""
)

http_endpoint_set_limiter = lib_function (
	"http_endpoint_set_limiter", [c_void_p, c_void_p], None,
	"""Sets the limiter of an endpoint (since cerver 2.1b-40), it is checked after the one of the cerver.

	It replaces the one that the endpoint would inherit from its groups, also its rate.

	Args:
		endpoint: The HttpEndpoint.
		limiter: An HttpLimiter of the same cerver (http_cerver_limiter_create ()), or None.
	"""
)

http_endpoint_add_before = lib_function (
	"http_endpoint_add_before", [c_void_p, c_void_p], c_uint8,
	"""Adds a middleware that runs before the handler of an endpoint.

	Args:
		endpoint: The HttpEndpoint.
		middleware: An HttpBeforeMiddleware kept by the caller.

	Returns:
		0 on success, 1 on error.
	"""
)

http_endpoint_add_after = lib_function (
	"http_endpoint_add_after", [c_void_p, c_void_p], c_uint8,
	"""Adds a middleware that runs after the handler of an endpoint.

	Args:
		endpoint: The HttpEndpoint.
		middleware: An HttpAfterMiddleware kept by the caller.

	Returns:
		0 on success, 1 on error.
	"""
)

# tree
http_tree_path_validate = lib_function (
	"http_tree_path_validate", [c_char_p, c_void_p, c_size_t], c_uint8,
	"""Validates the path of an endpoint, use http_tree_path_error () for the message.

	Args:
		path: The path, as bytes.
		error: A writable buffer that gets the error, or None.
		error_size: Its size, HTTP_TREE_ERROR_SIZE is enough.

	Returns:
		0 when it is valid, 1 on error.
	"""
)

http_tree_print = lib_function (
	"http_tree_print", [c_void_p], None,
	"""Prints a routes tree.

	Args:
		tree: The HttpTree.
	"""
)

http_tree_get_n_endpoints = lib_function (
	"http_tree_get_n_endpoints", [c_void_p], c_size_t,
	"""Returns how many endpoints a routes tree has.

	Args:
		tree: The HttpTree.

	Returns:
		The number of endpoints.
	"""
)

def http_tree_path_error (path: str | bytes) -> str | None:
	"""Validates the path of an endpoint.

	Args:
		path: The path, like "/users/:id<objectid>".

	Returns:
		The error, None when the path is valid.
	"""
	result = None

	buffer = create_string_buffer (HTTP_TREE_ERROR_SIZE)
	if (http_tree_path_validate (lib_c_string (path), buffer, HTTP_TREE_ERROR_SIZE)):
		result = lib_text (buffer.value)

	return result
