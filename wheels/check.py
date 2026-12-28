"""Checks an installed wheel of pycerver in a clean system: the library of the package, a request and a single copy.

	python3 wheels/check.py <directory of the probes>
"""

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile

from cerver.lib import CERVER_LIBRARY_DEFAULT_PATH
from cerver.lib import CERVER_LIBRARY_PACKAGED_PATH
from cerver.lib import lib
from cerver.http import HTTP_STATUS_OK
from cerver.http import REQUEST_METHOD_GET
from cerver.http import http_cerver_configuration
from cerver.http import http_cerver_get
from cerver.http import http_group
from cerver.http import http_response_json_send
from cerver.testing import HttpTestClient
from cerver.version import cerver_version_get

LIBRARY_NAME = "libcerver"
MAPS_PATH = "/proc/self/maps"
PROBE_NEEDS = "libneeds.so"
PROBE_OLD = "libold.so"
OLD_IMPORT = "import cerver"
LINKER_VARIABLE = "LD_LIBRARY_PATH"

# a library that needs libcerver.so is loaded before the package, that must use its copy
DEPENDENT_FIRST = """
import ctypes
import os
import sys

ctypes.CDLL (sys.argv[1])

import cerver

with open ("/proc/self/maps", encoding="utf-8") as maps:
	paths = {line.split ()[-1] for line in maps if "libcerver" in os.path.basename (line.split ()[-1])}

assert paths == {sys.argv[2]}, paths
"""

def hello (http_receive, request):
	"""GET /api/hello"""
	http_response_json_send (http_receive, HTTP_STATUS_OK, {"msg": "Hello from the wheel!"})

def create_service (port: int) -> int:
	"""Configures the cerver of the check in the port that the client chose."""
	service = http_cerver_configuration ("wheel", port=port)
	http_group (http_cerver_get (service), "api/hello", REQUEST_METHOD_GET, hello)

	return service

def loaded_libraries () -> set:
	"""Returns the paths of the copies of libcerver that the process has loaded."""
	paths = set ()
	with open (MAPS_PATH, encoding="utf-8") as maps:
		for line in maps:
			path = line.split ()[-1]
			if (LIBRARY_NAME in os.path.basename (path)):
				paths.add (path)

	return paths

def check_packaged () -> None:
	"""The library that was loaded is the one of the package."""
	assert lib._name == CERVER_LIBRARY_PACKAGED_PATH, lib._name
	assert loaded_libraries () == {os.path.realpath (CERVER_LIBRARY_PACKAGED_PATH)}, loaded_libraries ()

	with open (os.path.join (os.path.dirname (CERVER_LIBRARY_PACKAGED_PATH), "version.txt"), encoding="utf-8") as pinned:
		assert cerver_version_get ().decode () == pinned.read ().strip ()

def check_request () -> None:
	"""A cerver answers a request."""
	with HttpTestClient (create_service) as client:
		response = client.get ("/api/hello")

		assert response.status == 200, response.status
		assert response.json () == {"msg": "Hello from the wheel!"}

def check_single_copy (probes: str) -> None:
	"""A library that needs libcerver.so by its name uses the copy that is already loaded."""
	needs = ctypes.CDLL (os.path.join (probes, PROBE_NEEDS))
	needs.needs_cerver_version.restype = ctypes.c_char_p

	assert needs.needs_cerver_version () == cerver_version_get ()
	assert len (loaded_libraries ()) == 1, loaded_libraries ()

def check_old_library (probes: str) -> None:
	"""An old library in the default path is an error that names it, the one of the package is not used in silence."""
	shutil.copy (os.path.join (probes, PROBE_OLD), CERVER_LIBRARY_DEFAULT_PATH)

	try:
		result = subprocess.run (
			[sys.executable, "-c", OLD_IMPORT], capture_output=True, text=True, check=False
		)

	finally:
		os.remove (CERVER_LIBRARY_DEFAULT_PATH)

	assert result.returncode != 0
	assert "CerverLibraryError" in result.stderr, result.stderr
	assert CERVER_LIBRARY_DEFAULT_PATH in result.stderr, result.stderr
	assert CERVER_LIBRARY_PACKAGED_PATH in result.stderr, result.stderr

def check_old_library_of_the_linker (probes: str) -> None:
	"""An old library that only the system linker finds is an error with its path, it is not skipped."""
	with tempfile.TemporaryDirectory () as directory:
		old = os.path.join (os.path.realpath (directory), os.path.basename (CERVER_LIBRARY_DEFAULT_PATH))
		shutil.copy (os.path.join (probes, PROBE_OLD), old)

		result = subprocess.run (
			[sys.executable, "-c", OLD_IMPORT], capture_output=True, text=True, check=False,
			env={**os.environ, LINKER_VARIABLE: directory}
		)

		assert result.returncode != 0
		assert "CerverLibraryError" in result.stderr, result.stderr
		assert old in result.stderr, result.stderr

def check_dependent_first (probes: str) -> None:
	"""With a library that needs libcerver.so loaded before the package, the process still has a single copy."""
	with tempfile.TemporaryDirectory () as directory:
		# another file than the one of the package, so a second copy would show
		system = os.path.join (os.path.realpath (directory), os.path.basename (CERVER_LIBRARY_PACKAGED_PATH))
		shutil.copy (CERVER_LIBRARY_PACKAGED_PATH, system)

		result = subprocess.run (
			[sys.executable, "-c", DEPENDENT_FIRST, os.path.join (probes, PROBE_NEEDS), system],
			capture_output=True, text=True, check=False,
			env={**os.environ, LINKER_VARIABLE: directory}
		)

		assert result.returncode == 0, result.stderr

def main () -> int:
	probes = sys.argv[1]

	check_packaged ()
	check_request ()
	check_single_copy (probes)
	check_old_library (probes)
	check_old_library_of_the_linker (probes)
	check_dependent_first (probes)

	print (f"check: ok, cerver {cerver_version_get ().decode ()} from {loaded_libraries ().pop ()}")

	return 0

if __name__ == "__main__":
	sys.exit (main ())
