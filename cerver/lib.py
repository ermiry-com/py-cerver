"""Loading of libcerver and the declaration of its functions.

The library is loaded from the path in the ``CERVER_LIBRARY`` environment variable,
then from ``/usr/local/lib/libcerver.so`` (where ``make install`` of cerver puts it),
then by its name, as the system linker finds it (the one that the process already loaded,
``LD_LIBRARY_PATH`` and the paths of the system), and at last from the one that a compiled
package of pycerver brings (``cerver/bundled/libcerver.so``).
"""

import ctypes
import os
import re
from typing import Any

__all__ = [
	"CERVER_LIBRARY_VARIABLE", "CERVER_LIBRARY_DEFAULT_PATH", "CERVER_LIBRARY_NAME",
	"CERVER_LIBRARY_LINKER_NAME", "CERVER_LIBRARY_PACKAGED_PATH",
	"CERVER_MINIMUM_VERSION",
	"LIB_U32_MAX", "LIB_SIZE_MAX",
	"CerverLibraryError",
	"lib_version_key", "lib_check_version",
	"lib", "libc", "libc_free",
	"lib_functions", "lib_function", "lib_pointer",
	"LibOwnedPointer",
	"lib_take_c_string", "lib_c_string", "lib_text",
	"lib_unsigned_check"
]

CERVER_LIBRARY_VARIABLE = "CERVER_LIBRARY"
CERVER_LIBRARY_DEFAULT_PATH = "/usr/local/lib/libcerver.so"
CERVER_LIBRARY_NAME = "cerver"

# the name that the system linker looks for, a copy that the process already loaded is used again
CERVER_LIBRARY_LINKER_NAME = "libcerver.so"

LOADED_LIBRARIES_PATH = "/proc/self/maps"

# the library that a compiled package of pycerver brings, the last one that is looked for
CERVER_LIBRARY_PACKAGED_PATH = os.path.join (
	os.path.dirname (os.path.abspath (__file__)), "bundled", "libcerver.so"
)

# the libraries of the system that the packaged library needs
CERVER_LIBRARY_OPENSSL_NAMES = ("libssl.so.3", "libcrypto.so.3")

# the oldest cerver whose functions have the types that the package declares
CERVER_MINIMUM_VERSION = "2.3"

# a release like 2.0 or 2.0.1, or a beta like 2.0b-89
VERSION_PATTERN = re.compile (r"(\d+)\.(\d+)(?:\.(\d+))?(?:b-(\d+))?")

TEXT_ENCODING = "utf-8"

# the biggest numbers of a u32 and of a size_t
LIB_U32_MAX = (1 << 32) - 1
LIB_SIZE_MAX = (1 << (8 * ctypes.sizeof (ctypes.c_size_t))) - 1

class CerverLibraryError (ImportError):
	"""Raised when libcerver can not be found or loaded, or when it is too old."""

def lib_candidates () -> list:
	"""Returns the paths where libcerver is looked for, in order."""
	candidates = []

	configured = os.environ.get (CERVER_LIBRARY_VARIABLE)
	if (configured):
		candidates.append (configured)

	candidates.append (CERVER_LIBRARY_DEFAULT_PATH)

	candidates.append (CERVER_LIBRARY_LINKER_NAME)

	if (os.path.isfile (CERVER_LIBRARY_PACKAGED_PATH)):
		candidates.append (CERVER_LIBRARY_PACKAGED_PATH)

	return candidates

def lib_load_hint (candidate: str, error: OSError) -> str:
	"""Returns what to do when a path could not be loaded.

	Args:
		candidate: The path that failed.
		error: The error of the load.

	Returns:
		The hint, empty when there is nothing to add to the error.
	"""
	hint = ""

	is_packaged = (candidate == CERVER_LIBRARY_PACKAGED_PATH)
	needs_openssl = any (name in str (error) for name in CERVER_LIBRARY_OPENSSL_NAMES)
	if ((is_packaged) and (needs_openssl)):
		hint = (
			", the packaged libcerver needs the OpenSSL 3 of the system: "
			"install libssl3 (Debian, Ubuntu), or openssl-libs or openssl3-libs (Fedora, "
			"the second one where the system has a newer OpenSSL)"
		)

	return hint

def lib_loaded_path (candidate: str) -> str:
	"""Returns the path of the file that the system linker loaded for a candidate.

	Args:
		candidate: The path or the name that was loaded.

	Returns:
		The path of its file, the candidate itself when it can not be known.
	"""
	result = candidate

	if (os.sep not in candidate):
		try:
			with open (LOADED_LIBRARIES_PATH, encoding=TEXT_ENCODING) as loaded:
				paths = [line.split ()[-1] for line in loaded if (line.strip ())]

		except OSError:
			paths = []

		for path in paths:
			if (os.path.basename (path).startswith (candidate)):
				result = path
				break

	return result

def lib_blocks_packaged (candidate: str) -> bool:
	"""Returns if a path that could not be loaded stops the library of the package from taking its place.

	Args:
		candidate: The path that failed.

	Returns:
		True for the path of CERVER_LIBRARY and for a file that exists, they were asked for.
	"""
	is_configured = (candidate == os.environ.get (CERVER_LIBRARY_VARIABLE))
	is_packaged = (candidate == CERVER_LIBRARY_PACKAGED_PATH)

	# a name without a directory is looked for by the system linker, never in the current directory
	is_file = (os.sep in candidate) and (os.path.isfile (candidate))

	return (not is_packaged) and ((is_configured) or (is_file))

def lib_old_hint (path: str) -> str:
	"""Returns how to stop using an old library, when the package brings its own.

	Args:
		path: The path of the old library.

	Returns:
		The hint, empty when the package has no library of its own.
	"""
	hint = ""

	has_packaged = os.path.isfile (CERVER_LIBRARY_PACKAGED_PATH)
	if ((has_packaged) and (path != CERVER_LIBRARY_PACKAGED_PATH)):
		hint = (
			f"; update it, remove it (and run ldconfig), or set {CERVER_LIBRARY_VARIABLE}"
			f"={CERVER_LIBRARY_PACKAGED_PATH} to use the one of the package"
		)

	return hint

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
	blocked = []

	library = None
	for candidate in lib_candidates ():
		if ((candidate == CERVER_LIBRARY_PACKAGED_PATH) and (blocked)):
			raise CerverLibraryError (
				f"Failed to load libcerver from {', '.join (blocked)}, the one of the package "
				f"is not used in its place: fix it, remove it, or set {CERVER_LIBRARY_VARIABLE}"
				f"={CERVER_LIBRARY_PACKAGED_PATH} ({'; '.join (errors)})"
			)

		try:
			# the errno of a call is read with ctypes.get_errno ()
			library = ctypes.CDLL (candidate, use_errno=True)
			lib_check_version (library, lib_loaded_path (candidate))
			break

		except OSError as error:
			errors.append (f"{candidate}: {error}{lib_load_hint (candidate, error)}")

			if (lib_blocks_packaged (candidate)):
				blocked.append (candidate)

		except CerverLibraryError as error:
			raise CerverLibraryError (
				"; ".join ([str (error), *errors]) + lib_old_hint (lib_loaded_path (candidate))
			) from error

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

# the ones of lib_function_held ()
lib_functions_held: dict = {}

# the same library, for the functions that keep the GIL
lib_held = ctypes.PyDLL (lib._name, handle=lib._handle, use_errno=True)

def lib_function (name: str, argtypes: list | None, restype: Any, doc: str, keeps_gil: bool = False) -> Any:
	"""Declares a function of libcerver with its types and its documentation.

	Args:
		name: The name of the function in libcerver.
		argtypes: The ctypes of its arguments, None for a variadic function,
			whose arguments must be given already converted to ctypes values.
		restype: The ctypes of its result, None when it returns nothing.
		doc: Its docstring.
		keeps_gil: True for a function that is called for each response and ends at once. With other threads that wait,
			each time that the GIL is released is a switch of threads. Never for a function that sends, that waits, that
			calls the application, or that takes a mutex whose owner can wait for the GIL: the process would stop. If
			the log of cerver ever calls a function of Python, one that can write in it does not keep the GIL either.

	Returns:
		The function of the library, ready to be called.
	"""
	function = getattr (lib_held if (keeps_gil) else lib, name)

	if (argtypes is not None):
		function.argtypes = argtypes

	function.restype = restype
	function.__doc__ = doc

	lib_functions[name] = function

	return function

def lib_function_held (function: Any) -> Any:
	"""Returns a function of lib_function () that keeps the GIL, for the calls that are known to end at once.

	Args:
		function: The function, that keeps being the one of the application.
	"""
	held = lib_held[function.__name__]
	held.argtypes = function.argtypes
	held.restype = function.restype
	held.__doc__ = function.__doc__

	lib_functions_held[function.__name__] = held

	return held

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

def lib_pointer (value: Any) -> ctypes.c_void_p:
	"""Converts an address, or what works like one (_as_parameter_), into the argument of a variadic function.

	Args:
		value: An int, None, or an object with _as_parameter_ like the receive of an async handler.

	Returns:
		The c_void_p.
	"""
	return ctypes.c_void_p (getattr (value, "_as_parameter_", value))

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

def lib_unsigned_check (value: int, maximum: int, name: str) -> int:
	"""Checks a number that C gets without a sign: ctypes keeps its last bits, and a -1 would be the biggest one.

	Args:
		value: The number.
		maximum: The biggest one that fits.
		name: What it is, for the error.

	Returns:
		The number.

	Raises:
		TypeError: It is not a whole number.
		ValueError: It is out of its range.
	"""
	if ((not isinstance (value, int)) or isinstance (value, bool)):
		raise TypeError (f"The {name} is a whole number, not {type (value).__name__}")

	if (not (0 <= value <= maximum)):
		raise ValueError (f"The {name} {value} is not one from 0 to {maximum}")

	return value
