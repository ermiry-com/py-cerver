"""The priorities of the responses of HTTP/2 (cerver/http/http2/priority.h, RFC 9218, since cerver 2.1b-33).

A priority is an urgency and whether the client uses the response as it arrives: http_response_set_priority (),
http_endpoint_set_priority () and http_group_set_priority () set it.
"""

__all__ = ["HTTP2_PRIORITY_URGENCIES", "HTTP2_PRIORITY_DEFAULT_URGENCY"]

# the urgencies, from 0, the most urgent one, to 7
HTTP2_PRIORITY_URGENCIES = 8

# the urgency of a response without a priority
HTTP2_PRIORITY_DEFAULT_URGENCY = 3
