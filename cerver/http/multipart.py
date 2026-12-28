"""A part of a multipart/form-data request: a value or an uploaded file."""

from ctypes import c_void_p, c_char_p
from ctypes import c_int, c_uint, c_uint32, c_uint64, c_bool
from typing import TypeAlias

from ..lib import lib_function, lib_c_string, lib_text

from ..types.string import StringPointer

__all__ = [
	"HTTP_MULTI_PART_DIRNAME_SIZE", "HTTP_MULTI_PART_FILENAME_SIZE",
	"HTTP_MULTI_PART_GENERATED_FILENAME_SIZE", "HTTP_MULTI_PART_SAVED_FILENAME_SIZE",
	"HTTP_MULTI_PART_VALUE_SIZE", "HTTP_MULTI_PART_DEFAULT_FILENAME",
	"HTTP_MULTI_PART_FILENAME_NUMBER_SIZE", "HTTP_MULTI_PART_SAVED_NAME_MAX_SIZE",
	"HTTP_MULTI_PART_SAVED_EXTENSION_MAX_SIZE",
	"MultiPartType", "MULTI_PART_TYPE_NONE", "MULTI_PART_TYPE_FILE", "MULTI_PART_TYPE_VALUE",
	"http_multi_part_is_not_empty", "http_multi_part_get_type",
	"http_multi_part_is_file", "http_multi_part_is_value", "http_multi_part_get_name",
	"http_multi_part_get_original_filename", "http_multi_part_get_original_filename_len",
	"http_multi_part_get_filename", "http_multi_part_get_filename_len",
	"http_multi_part_get_generated_filename", "http_multi_part_get_generated_filename_len",
	"http_multi_part_set_generated_filename_variadic", "http_multi_part_set_generated_filename",
	"http_multi_part_get_n_reads", "http_multi_part_get_total_wrote", "http_multi_part_get_saved_size",
	"http_multi_part_get_error",
	"http_multi_part_get_saved_filename", "http_multi_part_get_saved_filename_len",
	"http_multi_part_get_moved_file", "http_multi_part_get_value", "http_multi_part_get_value_len",
	"http_multi_part_move_file",
	"http_multi_part_move_file_generate_destination_variadic",
	"http_multi_part_move_file_generate_destination",
	"http_multi_part_headers_print", "http_multi_part_print",
	"http_multi_part_filename_text", "http_multi_part_get_file"
]

HTTP_MULTI_PART_DIRNAME_SIZE = 1024
# deprecated since cerver 2.0b-82: the filename and the value grow in the arena of the request
HTTP_MULTI_PART_FILENAME_SIZE = 256
HTTP_MULTI_PART_GENERATED_FILENAME_SIZE = 512
HTTP_MULTI_PART_SAVED_FILENAME_SIZE = 1024
# deprecated since cerver 2.0b-82: the filename and the value grow in the arena of the request
HTTP_MULTI_PART_VALUE_SIZE = 256

HTTP_MULTI_PART_DEFAULT_FILENAME = "file"

# the name of a saved file is shortened to fit in the NAME_MAX of Linux (255)
# without the room of the number of a name that exists ("-64")
HTTP_MULTI_PART_FILENAME_NUMBER_SIZE = 4
HTTP_MULTI_PART_SAVED_NAME_MAX_SIZE = 255 - HTTP_MULTI_PART_FILENAME_NUMBER_SIZE
HTTP_MULTI_PART_SAVED_EXTENSION_MAX_SIZE = 16

# the format that sets a value as it is
MULTI_PART_FORMAT = b"%s"

MultiPartType: TypeAlias = c_int # type: ignore

MULTI_PART_TYPE_NONE = 0
MULTI_PART_TYPE_FILE = 1
MULTI_PART_TYPE_VALUE = 2

http_multi_part_is_not_empty = lib_function (
	"http_multi_part_is_not_empty", [c_void_p], c_bool,
	"""Returns if a part has a value or a file.

	Args:
		multi_part: The MultiPart.

	Returns:
		True if it is not empty.
	"""
)

http_multi_part_get_type = lib_function (
	"http_multi_part_get_type", [c_void_p], MultiPartType,
	"""Returns the type of a part.

	Args:
		multi_part: The MultiPart.

	Returns:
		MULTI_PART_TYPE_FILE or MULTI_PART_TYPE_VALUE.
	"""
)

http_multi_part_is_file = lib_function (
	"http_multi_part_is_file", [c_void_p], c_bool,
	"""Returns if a part is a file.

	Args:
		multi_part: The MultiPart.

	Returns:
		True for a file.
	"""
)

http_multi_part_is_value = lib_function (
	"http_multi_part_is_value", [c_void_p], c_bool,
	"""Returns if a part is a value.

	Args:
		multi_part: The MultiPart.

	Returns:
		True for a value.
	"""
)

http_multi_part_get_name = lib_function (
	"http_multi_part_get_name", [c_void_p], StringPointer,
	"""Returns the name of a part.

	Args:
		multi_part: The MultiPart.

	Returns:
		A StringPointer.
	"""
)

http_multi_part_get_original_filename = lib_function (
	"http_multi_part_get_original_filename", [c_void_p], c_char_p,
	"""Returns the filename of a file part as the client sent it: without its quotes, byte by byte (UTF-8
	included) and not sanitized. It is not safe as a path: use http_multi_part_get_filename () or the
	saved filename for the file system.

	Args:
		multi_part: The MultiPart.

	Returns:
		The original filename, as bytes; empty if it has none.
	"""
)

http_multi_part_get_original_filename_len = lib_function (
	"http_multi_part_get_original_filename_len", [c_void_p], c_int,
	"""Returns the length of the original filename of a file part.

	Args:
		multi_part: The MultiPart.

	Returns:
		The length, 0 if it has none.
	"""
)

http_multi_part_get_filename = lib_function (
	"http_multi_part_get_filename", [c_void_p], c_char_p,
	"""Returns the original filename of a file part, sanitized. It is whole since cerver 2.0b-82,
	it was cut at 255 bytes; only the name of the saved file is shortened.

	Args:
		multi_part: The MultiPart.

	Returns:
		The filename, as bytes.
	"""
)

http_multi_part_get_filename_len = lib_function (
	"http_multi_part_get_filename_len", [c_void_p], c_int,
	"""Returns the length of the original filename of a file part.

	Args:
		multi_part: The MultiPart.

	Returns:
		The length.
	"""
)

http_multi_part_get_generated_filename = lib_function (
	"http_multi_part_get_generated_filename", [c_void_p], c_char_p,
	"""Returns the filename that the uploads filename generator gave to a file part.

	Args:
		multi_part: The MultiPart.

	Returns:
		The filename, as bytes, b"" without a generator.
	"""
)

http_multi_part_get_generated_filename_len = lib_function (
	"http_multi_part_get_generated_filename_len", [c_void_p], c_int,
	"""Returns the length of the generated filename of a file part.

	Args:
		multi_part: The MultiPart.

	Returns:
		The length.
	"""
)

http_multi_part_set_generated_filename_variadic = lib_function (
	"http_multi_part_set_generated_filename", None, None,
	"""Sets the generated filename of a file part with a printf format (variadic).

	Args:
		multi_part: The MultiPart, as c_void_p.
		format: The format, as bytes, followed by its arguments.
	"""
)

def http_multi_part_set_generated_filename (mpart: int, filename: str | bytes) -> None:
	"""Sets the filename of a file part, from an uploads filename generator.

	Args:
		mpart: The MultiPart.
		filename: The filename.
	"""
	http_multi_part_set_generated_filename_variadic (
		c_void_p (mpart), c_char_p (MULTI_PART_FORMAT), c_char_p (lib_c_string (filename))
	)

http_multi_part_get_n_reads = lib_function (
	"http_multi_part_get_n_reads", [c_void_p], c_uint32,
	"""Returns how many reads it took to receive a file part.

	Args:
		multi_part: The MultiPart.

	Returns:
		The number of reads.
	"""
)

http_multi_part_get_total_wrote = lib_function (
	"http_multi_part_get_total_wrote", [c_void_p], c_uint32,
	"""Returns the bytes of a file part that were written to its file, see http_multi_part_get_saved_size ().

	Args:
		multi_part: The MultiPart.

	Returns:
		The bytes, 4294967295 for a file of more than 4 GB.
	"""
)

http_multi_part_get_saved_size = lib_function (
	"http_multi_part_get_saved_size", [c_void_p], c_uint64,
	"""Returns the bytes of a file part that were written to its file, of any size (since cerver 2.1b-39).

	Args:
		multi_part: The MultiPart.

	Returns:
		The bytes.
	"""
)

http_multi_part_get_error = lib_function (
	"http_multi_part_get_error", [c_void_p], c_int,
	"""Returns the errno of the open () or write () that failed to save a file part.

	Args:
		multi_part: The MultiPart.

	Returns:
		The errno, 0 if it was saved completely.
	"""
)

http_multi_part_get_saved_filename = lib_function (
	"http_multi_part_get_saved_filename", [c_void_p], c_char_p,
	"""Returns the path where a file part was saved.

	Args:
		multi_part: The MultiPart.

	Returns:
		The path, as bytes.
	"""
)

http_multi_part_get_saved_filename_len = lib_function (
	"http_multi_part_get_saved_filename_len", [c_void_p], c_int,
	"""Returns the length of the path where a file part was saved.

	Args:
		multi_part: The MultiPart.

	Returns:
		The length.
	"""
)

http_multi_part_get_moved_file = lib_function (
	"http_multi_part_get_moved_file", [c_void_p], c_bool,
	"""Returns if the file of a part was moved with http_multi_part_move_file ().

	Args:
		multi_part: The MultiPart.

	Returns:
		True if it was moved.
	"""
)

http_multi_part_get_value = lib_function (
	"http_multi_part_get_value", [c_void_p], c_char_p,
	"""Returns the value of a value part.

	Args:
		multi_part: The MultiPart.

	Returns:
		The value, as bytes.
	"""
)

http_multi_part_get_value_len = lib_function (
	"http_multi_part_get_value_len", [c_void_p], c_int,
	"""Returns the length of the value of a value part.

	Args:
		multi_part: The MultiPart.

	Returns:
		The length.
	"""
)

http_multi_part_move_file = lib_function (
	"http_multi_part_move_file", [c_void_p, c_char_p], c_uint,
	"""Moves the saved file of a part, it is not deleted with the uploads of the request.

	Args:
		mpart: The MultiPart.
		destination_path: The new path, as bytes.

	Returns:
		0 on success, 1 on error.
	"""
)

http_multi_part_move_file_generate_destination_variadic = lib_function (
	"http_multi_part_move_file_generate_destination", None, c_uint,
	"""Works like http_multi_part_move_file () with a printf format (variadic).

	Args:
		mpart: The MultiPart, as c_void_p.
		format: The format, as bytes, followed by its arguments.

	Returns:
		0 on success, 1 on error.
	"""
)

def http_multi_part_move_file_generate_destination (mpart: int, destination: str | bytes) -> int:
	"""Moves the saved file of a part to a path.

	Args:
		mpart: The MultiPart.
		destination: The new path.

	Returns:
		0 on success, 1 on error.
	"""
	return http_multi_part_move_file_generate_destination_variadic (
		c_void_p (mpart), c_char_p (MULTI_PART_FORMAT), c_char_p (lib_c_string (destination))
	)

http_multi_part_headers_print = lib_function (
	"http_multi_part_headers_print", [c_void_p], None,
	"""Prints the headers of a part.

	Args:
		mpart: The MultiPart.
	"""
)

http_multi_part_print = lib_function (
	"http_multi_part_print", [c_void_p], None,
	"""Prints a part.

	Args:
		mpart: The MultiPart.
	"""
)

def http_multi_part_filename_text (filename: bytes | None) -> str | None:
	"""Returns a filename of cerver as text.

	Args:
		filename: The bytes of the filename.

	Returns:
		The text, None when there is none or it is not utf-8.
	"""
	return lib_text (filename) if (filename) else None

def http_multi_part_get_file (mpart: int) -> dict:
	"""Returns the filenames of a file part.

	A file input without a file has no filenames, so they are None.

	Args:
		mpart: The MultiPart.

	Returns:
		A dict with "original" (the sanitized one), "client" (as the client sent it, since cerver 2.0b-82),
		"saved" and "generated" (when there is one), empty for a value part.
	"""
	values = dict ()

	if (http_multi_part_is_file (mpart)):
		values["original"] = http_multi_part_filename_text (http_multi_part_get_filename (mpart))
		values["client"] = http_multi_part_filename_text (http_multi_part_get_original_filename (mpart))

		generated = http_multi_part_filename_text (http_multi_part_get_generated_filename (mpart))
		if (generated):
			values["generated"] = generated

		values["saved"] = http_multi_part_filename_text (http_multi_part_get_saved_filename (mpart))

	return values
