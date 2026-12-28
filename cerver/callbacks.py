"""The references to the Python functions that cerver calls from C.

A function given to cerver as a callback must live as long as cerver may call it:
ctypes releases the C thunk of a callback when its Python object is collected, and
cerver would then jump to freed memory. Every high level function of the package
keeps the callbacks that it creates here; the raw bindings expect a callback that
the caller already keeps.
"""

import inspect
import operator
from collections.abc import AsyncIterator
from collections.abc import Iterator
from concurrent.futures import Future
from typing import Any, Callable

from .utils.log import cerver_log_error

__all__ = [
	"callbacks", "callback_keep", "callback_wrap", "callback_release"
]

# the names of the types of True and False, in Python and in NumPy 1 and 2
BOOLEAN_TYPES = ("bool", "bool_")

# the kept callbacks by their id, so a callback registered twice is kept once
callbacks: dict = {}

# what cerver gets from a function that decides something and fails, always a no, and who reads its results,
# by the type of its callback
callback_failures: dict = {}

def callback_own_type (name: str, base: Any) -> Any:
	"""Returns a type of callback that nobody shares: ctypes gives the same one to two with the same arguments."""
	return type (base) (name, (base, ), {
		"_flags_": base._flags_, "_restype_": base._restype_, "_argtypes_": base._argtypes_
	})

def callback_number (result: Any) -> int:
	"""Returns a result that is a number, also one of another library like NumPy, any other one is an error."""
	return operator.index (result)

def callback_status (result: Any) -> int:
	"""Returns a result where only 0 accepts: C keeps the last bits of a number, and 256 in one byte is a 0."""
	return 0 if (callback_number (result) == 0) else 1

def callback_authentication (result: Any) -> int:
	"""Returns the result of an authentication for C: only a 0 accepts, and False is a no although it is equal to 0."""
	return 1 if (type (result).__name__ in BOOLEAN_TYPES) else callback_status (result)

def callback_pointer (result: Any) -> int | None:
	"""Returns a result that is an address, or None."""
	return None if (result is None) else callback_number (result)

def callback_truth (result: Any) -> bool:
	"""Returns if a result is true, one that did not run yet is always true and decides nothing."""
	if ((inspect.isawaitable (result)) or (isinstance (result, (AsyncIterator, Future, Iterator)))):
		raise TypeError ("It is async, an iterator or a future")

	return bool (result)

def callback_failed (error: BaseException) -> None:
	"""Writes the type of the exception of a function that decides, never its text; it does not raise."""
	try:
		cerver_log_error (f"A function that decides failed: {type (error).__name__}")

	except BaseException:
		pass

def callback_decide (function: Callable, failure: Any, read: Callable) -> Callable:
	"""Returns a function that decides if something is let in, that says no when it fails.

	Args:
		function: The function of the application.
		failure: The value that says no, for an exception or for a result that can not be read.
		read: Returns the value for C of a result of the function, or raises.

	Returns:
		The function for its callback.
	"""
	def decide (*arguments: Any) -> Any:
		result = failure

		try:
			result = read (function (*arguments))

		except BaseException as error:
			callback_failed (error)

		return result

	return decide

def callback_keep (callback: Any) -> Any:
	"""Keeps a callback for as long as the process lives.

	Args:
		callback: A ctypes function (an instance of a CFUNCTYPE type).

	Returns:
		The same callback.
	"""
	callbacks[id (callback)] = callback
	return callback

def callback_wrap (function: Callable, callback_type: Any) -> Any:
	"""Returns a function as a callback of a ctypes type and keeps it.

	A function that already is a callback of the type is kept as it is. One that decides on a request, that validates a
	param or that receives a file or the data of a connection says no when it raises or when its result is of another type.
	A callback made with the type itself, without this function, does not: C reads what was in its memory.

	Args:
		function: A Python function, or a callback of the type.
		callback_type: The CFUNCTYPE type that cerver expects.

	Returns:
		The kept callback of the type.
	"""
	callback = function
	if (not isinstance (function, callback_type)):
		if (callback_type in callback_failures):
			function = callback_decide (function, *callback_failures[callback_type])

		callback = callback_type (function)

	return callback_keep (callback)

def callback_release (callback: Any) -> None:
	"""Stops keeping a callback, only when cerver will never call it again.

	Args:
		callback: A callback kept with callback_keep () or callback_wrap ().
	"""
	callbacks.pop (id (callback), None)
