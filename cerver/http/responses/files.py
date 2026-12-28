"""The responses with a file, a video or a text."""

from ctypes import c_void_p, c_char_p, c_size_t, c_uint8

from ...lib import lib_function, lib_c_string
from ...lib import lib_pointer

from ..status import HttpStatus

__all__ = [
	"HTTP_RESPONSE_FILE_CHUNK_SIZE", "HTTP_RESPONSE_VIDEO_CHUNK_SIZE",
	"http_response_send_file", "http_response_send_file_generate_variadic",
	"http_response_send_file_generate",
	"http_response_render_text",
	"http_response_handle_video", "http_response_handle_video_generate_variadic",
	"http_response_handle_video_generate",
	"http_cerver_set_video_chunk_size"
]

HTTP_RESPONSE_FILE_CHUNK_SIZE = 2097152
HTTP_RESPONSE_VIDEO_CHUNK_SIZE = 2097152

# the format that gives a filename as it is
FILENAME_FORMAT = b"%s"

http_response_send_file = lib_function (
	"http_response_send_file", [c_void_p, HttpStatus, c_char_p], c_uint8,
	"""Sends a file with its content type, with sendfile ().

	With HTTP_STATUS_OK, a GET that asks for a Range gets a 206 with those bytes, or a 416 when the file does not have
	them. Several ranges, or an If-Range of another version, get the whole file.

	Args:
		http_receive: The HttpReceive of the request.
		status: An HTTP_STATUS_* value.
		filename: The path, as bytes.

	Returns:
		0 on success, 1 if the path is not a regular file, it can not be opened or it was not sent. For the first two
		nothing was sent, and the request is answered with 500 when the handler returns. They can not be told apart from
		a send that failed after its header: a handler that wants its own answer checks the file before the call, and
		sends nothing after a 1.
	"""
)

http_response_send_file_generate_variadic = lib_function (
	"http_response_send_file_generate", None, c_uint8,
	"""Works like http_response_send_file () with a printf format for the path (variadic).

	Args:
		http_receive: The HttpReceive, as c_void_p.
		status: An HTTP_STATUS_* value, as c_int.
		format: The format, as bytes, followed by its arguments.

	Returns:
		0 on success, 1 on error.
	"""
)

def http_response_send_file_generate (http_receive: int, status: int, filename: str | bytes) -> int:
	"""Sends a file with its content type.

	Args:
		http_receive: The HttpReceive of the request.
		status: An HTTP_STATUS_* value.
		filename: The path.

	Returns:
		0 on success, 1 on error.
	"""
	return http_response_send_file_generate_variadic (
		lib_pointer (http_receive), HttpStatus (status),
		c_char_p (FILENAME_FORMAT), c_char_p (lib_c_string (filename))
	)

http_response_render_text = lib_function (
	"http_response_render_text", [c_void_p, HttpStatus, c_char_p, c_size_t], c_uint8,
	"""Sends a text with the text/html content type.

	Args:
		http_receive: The HttpReceive of the request.
		status: An HTTP_STATUS_* value.
		text: The text, as bytes.
		text_len: Its length in bytes.

	Returns:
		0 on success, 1 on error.
	"""
)

http_cerver_set_video_chunk_size = lib_function (
	"http_cerver_set_video_chunk_size", [c_void_p, c_size_t], None,
	"""Sets the most bytes that http_response_handle_video () sends for a range without an end
	(bytes=N-), cerver 2.1b-29 (#376).

	Args:
		http_cerver: The HttpCerver.
		chunk_size: The bytes, 0 restores the default, HTTP_RESPONSE_VIDEO_CHUNK_SIZE.
	"""
)

http_response_handle_video = lib_function (
	"http_response_handle_video", [c_void_p, c_char_p], c_uint8,
	"""Sends a video with the Range of the request, as RFC 9110 says (cerver 2.0b-75).

	Without a valid Range the whole video goes with 200, a range inside the video
	with 206 (bytes=N-M includes M), and one that starts after its end gets 416. A HEAD
	request only gets the header of the whole video.

	Args:
		http_receive: The HttpReceive of the request.
		filename: The path of the video, as bytes.

	Returns:
		0 on success, 1 if the path is not a regular file, it can not be opened or it was not sent. For the first two
		nothing was sent, and the request is answered with 500 when the handler returns. They can not be told apart from
		a send that failed after its header: a handler that wants its own answer checks the file before the call, and
		sends nothing after a 1.
	"""
)

http_response_handle_video_generate_variadic = lib_function (
	"http_response_handle_video_generate", None, c_uint8,
	"""Works like http_response_handle_video () with a printf format for the path (variadic).

	Args:
		http_receive: The HttpReceive, as c_void_p.
		format: The format, as bytes, followed by its arguments.

	Returns:
		0 on success, 1 on error.
	"""
)

def http_response_handle_video_generate (http_receive: int, filename: str | bytes) -> int:
	"""Sends the part of a video that the Range of the request asks for.

	Args:
		http_receive: The HttpReceive of the request.
		filename: The path of the video.

	Returns:
		0 on success, 1 on error.
	"""
	return http_response_handle_video_generate_variadic (
		lib_pointer (http_receive), c_char_p (FILENAME_FORMAT), c_char_p (lib_c_string (filename))
	)
