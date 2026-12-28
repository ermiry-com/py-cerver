"""Unit tests for version.py - the version prints of pycerver and cerver.

Bugs these tests fixed:
- pycerver_version_print_version_id () and _name () read version.id and version.name
  of a dict, so they raised AttributeError
"""

import pytest
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cerver import lib
from cerver.lib import CERVER_MINIMUM_VERSION
from cerver.lib import CERVER_UNSUPPORTED_VERSION
from cerver.lib import CerverLibraryError
from cerver.lib import lib_check_version
from cerver.lib import lib_version_key

from cerver.version import cerver_version_get
from cerver.version import cerver_version_print_full
from cerver.version import cerver_version_print_version_id
from cerver.version import cerver_version_print_version_name
from cerver.version import pycerver_version_print_full
from cerver.version import pycerver_version_print_version_id
from cerver.version import pycerver_version_print_version_name
from cerver.version import version
from cerver.version import PYCERVER_VERSION

pytestmark = [pytest.mark.unit]

PACKAGE_ROOT = Path (__file__).resolve ().parent.parent.parent
README_VERSION_PATTERN = re.compile (r"(?:pycerver==|/tags/)([0-9.]+(?:b-?[0-9]+)?)")

README_ROW_PATTERN = re.compile (r"^\| ([0-9.]+) \| ([^|]+) \|", re.MULTILINE)

# the ones before cerver changed the names of its functions with _by_
OLD_UNSUPPORTED_VERSIONS = {"1.1.1": "2.0b-74", "1.1": "2.0b-74", "1.0": "2.0b-74"}

LIBRARY_PATH = "/opt/libcerver.so"
CONFIGURED_PATH = "/srv/libcerver.so"

# in the order of the versions, that is not the one of their texts
ORDERED_VERSIONS = [
	"1.9.9", "1.9.10", "2.0b-9", "2.0b-88", "2.0b-89", "2.0b-100", "2.0", "2.0.1", "2.0.2", "2.0.4", "2.0.10",
	"2.1b-1", "2.1b-37", "2.1", "2.1.1", "2.2", "3.0b-1", "3.0", "10.0"
]

FIRST_UNSUPPORTED_BETA = "2.1b-1"

def library_with_version (version: str) -> SimpleNamespace:
	return SimpleNamespace (cerver_version_get=Mock (return_value=version.encode ("utf-8")))

class TestVersion:

	def test_version_values (self):
		assert version["id"]
		assert version["name"]

	@pytest.mark.parametrize ("version_print", [
		pycerver_version_print_full,
		pycerver_version_print_version_id,
		pycerver_version_print_version_name,
		cerver_version_print_full,
		cerver_version_print_version_id,
		cerver_version_print_version_name
	])
	def test_print (self, version_print):
		version_print ()

class TestReadme:

	def test_it_installs_this_version (self):
		text = (PACKAGE_ROOT / "README.md").read_text (encoding="utf-8")

		assert [found.rstrip (".") for found in README_VERSION_PATTERN.findall (text)] == [PYCERVER_VERSION]
		assert f"| {PYCERVER_VERSION} | {CERVER_MINIMUM_VERSION} or newer, before {CERVER_UNSUPPORTED_VERSION} |" in text

	def test_every_version_of_the_table_says_the_cerver_that_it_does_not_take (self):
		text = (PACKAGE_ROOT / "README.md").read_text (encoding="utf-8")
		rows = README_ROW_PATTERN.findall (text)

		assert rows[0][0] == PYCERVER_VERSION
		for name, needed in rows:
			assert needed.endswith (f" or newer, before {OLD_UNSUPPORTED_VERSIONS.get (name, CERVER_UNSUPPORTED_VERSION)}"), name

	def test_the_file_of_the_version (self):
		assert (PACKAGE_ROOT / "version.txt").read_text ().strip () == PYCERVER_VERSION

class TestLibraryVersion:

	def test_loaded_library (self):
		assert lib_version_key (cerver_version_get ().decode ("utf-8")) >= lib_version_key (CERVER_MINIMUM_VERSION)
		assert version["cerver"] == CERVER_MINIMUM_VERSION

	def test_order_of_the_versions (self):
		keys = [lib_version_key (value) for value in ORDERED_VERSIONS]

		assert len (set (keys)) == len (keys)
		assert sorted (keys) == keys

	@pytest.mark.parametrize ("value", ["", "2", "2.0b", "2.0b-", "2.0b-89 ", "2.0-rc1", "v2.0"])
	def test_value_that_is_not_a_version (self, value):
		with pytest.raises (ValueError):
			lib_version_key (value)

	@pytest.mark.parametrize ("value", ORDERED_VERSIONS)
	def test_the_versions_that_the_package_takes (self, value):
		library = library_with_version (value)

		if (ORDERED_VERSIONS.index (value) < ORDERED_VERSIONS.index (CERVER_MINIMUM_VERSION)):
			with pytest.raises (CerverLibraryError, match=f"needs cerver {CERVER_MINIMUM_VERSION} or newer.*is {value}$"):
				lib_check_version (library, LIBRARY_PATH)

		elif (ORDERED_VERSIONS.index (value) >= ORDERED_VERSIONS.index (FIRST_UNSUPPORTED_BETA)):
			with pytest.raises (CerverLibraryError, match=f"before 2.1, .*{LIBRARY_PATH} is {value}: install a cerver 2.0"):
				lib_check_version (library, LIBRARY_PATH)

		else:
			lib_check_version (library, LIBRARY_PATH)

	@pytest.mark.parametrize ("value", [b"", b"2.0-rc1", b"custom", b"\xff", None])
	def test_library_with_an_unknown_version (self, value):
		library = SimpleNamespace (cerver_version_get=lambda: value)

		with pytest.raises (CerverLibraryError, match="has an unknown version: ") as raised:
			lib_check_version (library, LIBRARY_PATH)

		assert LIBRARY_PATH in str (raised.value)
		assert repr (value) in str (raised.value)

	def test_library_without_its_version (self):
		with pytest.raises (CerverLibraryError, match=f"needs cerver {CERVER_MINIMUM_VERSION} or newer.*is older$"):
			lib_check_version (SimpleNamespace (), LIBRARY_PATH)

class TestLibraryLoad:

	def _load (self, libraries):
		def open_library (path):
			if (path not in libraries):
				raise OSError ("cannot open shared object file")

			return library_with_version (libraries[path])

		with patch.object (lib, "lib_candidates", return_value=[CONFIGURED_PATH, LIBRARY_PATH]):
			with patch.object (lib.ctypes, "CDLL", side_effect=open_library):
				return lib.lib_load ()

	def test_first_path (self):
		library = self._load ({CONFIGURED_PATH: CERVER_MINIMUM_VERSION, LIBRARY_PATH: "2.0.10"})

		assert library.cerver_version_get () == CERVER_MINIMUM_VERSION.encode ("utf-8")

	def test_old_library_does_not_try_the_next_path (self):
		with pytest.raises (CerverLibraryError, match=f"the one in {CONFIGURED_PATH} is 2.0b-88$"):
			self._load ({CONFIGURED_PATH: "2.0b-88", LIBRARY_PATH: CERVER_MINIMUM_VERSION})

	def test_unsupported_library_does_not_try_the_next_path (self):
		with pytest.raises (CerverLibraryError, match=f"the one in {CONFIGURED_PATH} is 2.1: .*1.2 line"):
			self._load ({CONFIGURED_PATH: "2.1", LIBRARY_PATH: CERVER_MINIMUM_VERSION})

	def test_old_library_after_a_path_that_failed (self):
		message = f"the one in {LIBRARY_PATH} is 2.0b-88; {CONFIGURED_PATH}: cannot open"

		with pytest.raises (CerverLibraryError, match=message):
			self._load ({LIBRARY_PATH: "2.0b-88"})

	def test_without_a_library (self):
		with pytest.raises (CerverLibraryError, match="Failed to load libcerver"):
			self._load ({})
