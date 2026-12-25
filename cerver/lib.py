"""Loading of libcerver and the declaration of its functions.

The library is loaded from the path in the ``CERVER_LIBRARY`` environment variable,
then from ``/usr/local/lib/libcerver.so`` (where ``make install`` of cerver puts it),
and at last from the paths of the system linker.
"""

import ctypes
import ctypes.util
import os
import re
from typing import Any

__all__ = [
	"CERVER_LIBRARY_VARIABLE", "CERVER_LIBRARY_DEFAULT_PATH", "CERVER_LIBRARY_NAME",
	"CERVER_MINIMUM_VERSION",
	"CerverLibraryError",
	"lib_version_key", "lib_check_version",
	"lib", "libc", "libc_free",
	"lib_functions", "lib_function",
	"LibOwnedPointer",
	"lib_take_c_string", "lib_c_string", "lib_text"
]

CERVER_LIBRARY_VARIABLE = "CERVER_LIBRARY"
CERVER_LIBRARY_DEFAULT_PATH = "/usr/local/lib/libcerver.so"
CERVER_LIBRARY_NAME = "cerver"

# the oldest cerver whose functions have the types that the package declares
CERVER_MINIMUM_VERSION = "2.1b-38"

# a release like 2.0 or 2.0.1, or a beta like 2.0b-89
VERSION_PATTERN = re.compile (r"(\d+)\.(\d+)(?:\.(\d+))?(?:b-(\d+))?")

TEXT_ENCODING = "utf-8"

class CerverLibraryError (ImportError):
	"""Raised when libcerver can not be found or loaded, or when it is too old."""

def lib_candidates () -> list:
	"""Returns the paths where libcerver is looked for, in order."""
	candidates = []

	configured = os.environ.get (CERVER_LIBRARY_VARIABLE)
	if (configured):
		candidates.append (configured)

	candidates.append (CERVER_LIBRARY_DEFAULT_PATH)

	found = ctypes.util.find_library (CERVER_LIBRARY_NAME)
	if (found):
		candidates.append (found)

	return candidates

def lib_version_key (version: str) -> tuple:
	"""Converts the id of a version of cerver into a value that is compared in the order of the versions.

	Args:
		version: The id, like 2.0b-89, 2.0 or 2.0.1.

	Returns:
		Its numbers, where a release goes after all of its betas.

	Raises:
		ValueError: If it is not the id of a version.
	"""
	found = VERSION_PATTERN.fullmatch (version)
	if (found is None):
		raise ValueError (f"Invalid version of cerver: {version}")

	major, minor, patch, beta = found.groups ()

	return (int (major), int (minor), int (patch or 0), beta is None, int (beta or 0))

def lib_check_version (library: Any, path: str) -> None:
	"""Checks that a loaded library is not older than the one that the package needs.

	Args:
		library: The loaded library.
		path: The path where it was found, for the error.

	Raises:
		CerverLibraryError: If it is older than CERVER_MINIMUM_VERSION, or its version is not one of cerver.
	"""
	needed = f"pycerver needs cerver {CERVER_MINIMUM_VERSION} or newer"

	try:
		version_get = library.cerver_version_get

	except AttributeError as error:
		raise CerverLibraryError (f"{needed}, the one in {path} is older") from error

	version_get.argtypes = []
	version_get.restype = ctypes.c_char_p

	version = version_get ()

	try:
		is_older = lib_version_key (version.decode (TEXT_ENCODING)) < lib_version_key (CERVER_MINIMUM_VERSION)

	except (AttributeError, ValueError) as error:
		raise CerverLibraryError (f"{needed}, the one in {path} has an unknown version: {version}") from error

	if (is_older):
		raise CerverLibraryError (f"{needed}, the one in {path} is {version.decode (TEXT_ENCODING)}")

def lib_load () -> ctypes.CDLL:
	"""Loads libcerver from the first path that has it, an old one there is an error and the next paths are not tried.

	Returns:
		The loaded library.

	Raises:
		CerverLibraryError: If no path has a library that can be loaded, or if it is too old.
	"""
	errors = []

	library = None
	for candidate in lib_candidates ():
		try:
			# the errno of a call is read with ctypes.get_errno ()
			library = ctypes.CDLL (candidate, use_errno=True)
			lib_check_version (library, candidate)
			break

		except OSError as error:
			errors.append (f"{candidate}: {error}")

		except CerverLibraryError as error:
			raise CerverLibraryError ("; ".join ([str (error), *errors])) from error

	if (library is None):
		raise CerverLibraryError (
			"Failed to load libcerver, install cerver or set "
			f"{CERVER_LIBRARY_VARIABLE} to its path ({'; '.join (errors)})"
		)

	return library

lib = lib_load ()

# the C library of the process, used to free the memory that cerver allocates for the caller
libc = ctypes.CDLL (None)

libc_free = libc.free
libc_free.argtypes = [ctypes.c_void_p]
libc_free.restype = None

# every function that the package declares, by its name in libcerver
lib_functions: dict = {}

def lib_function (name: str, argtypes: list | None, restype: Any, doc: str) -> Any:
	"""Declares a function of libcerver with its types and its documentation.

	Args:
		name: The name of the function in libcerver.
		argtypes: The ctypes of its arguments, None for a variadic function,
			whose arguments must be given already converted to ctypes values.
		restype: The ctypes of its result, None when it returns nothing.
		doc: Its docstring.

	Returns:
		The function of the library, ready to be called.
	"""
	function = getattr (lib, name)

	if (argtypes is not None):
		function.argtypes = argtypes

	function.restype = restype
	function.__doc__ = doc

	lib_functions[name] = function

	return function

class LibOwnedPointer (ctypes.c_void_p):
	"""The type of an argument that cerver frees: it only takes an address, never the memory of a Python object."""

	@classmethod
	def from_param (cls, value: Any) -> Any:
		"""Checks an argument before the call, ctypes calls it.

		Args:
			value: The address of memory allocated with malloc (), as an int or a c_void_p, or None (NULL).

		Raises:
			TypeError: The value is another thing, like bytes, that cerver would free; the caller of the function gets
				it as a ctypes.ArgumentError.
		"""
		if ((value is not None) and (not isinstance (value, (int, ctypes.c_void_p)))):
			raise TypeError (f"cerver frees this argument, it takes an address and not {type (value).__name__}")

		return ctypes.c_void_p.from_param (value)

def lib_take_c_string (pointer: int | None) -> bytes | None:
	"""Copies a C string that cerver allocated for the caller and frees it.

	Args:
		pointer: The address of the string, None or 0 for a NULL one.

	Returns:
		The bytes of the string, None for a NULL one.
	"""
	result = None
	if (pointer):
		result = ctypes.string_at (pointer)
		libc_free (pointer)

	return result

def lib_c_string (value: str | bytes | None) -> bytes | None:
	"""Converts a value given by the caller into the bytes that a C string argument expects.

	Args:
		value: A str (encoded as utf-8), bytes or None (NULL).

	Returns:
		The bytes, or None.
	"""
	result = value
	if (isinstance (value, str)):
		result = value.encode (TEXT_ENCODING)

	return result

def lib_text (value: bytes | None) -> str | None:
	"""Converts the bytes of a C string into text.

	Args:
		value: The bytes, None for a NULL string.

	Returns:
		The text, None when it is NULL or it is not valid utf-8.
	"""
	result = None
	if (value is not None):
		try:
			result = value.decode (TEXT_ENCODING)

		except UnicodeDecodeError:
			pass

	return result
