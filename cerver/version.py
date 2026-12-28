"""The version of pycerver and the one of the cerver that it uses."""

from ctypes import c_char_p

from .lib import CERVER_MINIMUM_VERSION
from .lib import lib_function
from .lib import lib_text

__all__ = [
	"PYCERVER_VERSION", "PYCERVER_VERSION_NAME", "PYCERVER_VERSION_DATE",
	"PYCERVER_VERSION_TIME", "PYCERVER_VERSION_AUTHOR",
	"PYCERVER_CERVER_VERSION",
	"cerver_version"
]

PYCERVER_VERSION = "2.0b-1"
PYCERVER_VERSION_NAME = "Beta 2.0b-1"
PYCERVER_VERSION_DATE = "27/12/2026"
PYCERVER_VERSION_TIME = "23:02 CST"
PYCERVER_VERSION_AUTHOR = "Erick Salas"

# the oldest cerver that this release works with
PYCERVER_CERVER_VERSION = CERVER_MINIMUM_VERSION

cerver_version_get = lib_function (
	"cerver_version_get", [], c_char_p,
	"""Returns the id of the version of the libcerver that is loaded, as bytes."""
)

def cerver_version () -> str | None:
	"""Returns the id of the version of the libcerver that is loaded, like 3.0b-34."""
	return lib_text (cerver_version_get ())
