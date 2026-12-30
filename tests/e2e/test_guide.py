"""Every block of code of the guide runs: its files are written, its services answer, its commands
end with 0 and they write what the guide says. A block that nothing runs fails here.

A chapter says what it needs besides pycerver in a line like <!-- guide-needs: mongo flask -->;
without it the chapter is skipped, and with GUIDE_TESTS_REQUIRE_ALL=1, as in the job of the guide, it fails.
"""

import importlib.util
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

import cerver.http

from e2e.conftest import output, wait_listening
from e2e.conftest import POLL_SECONDS, SERVER_ADDRESS, STOP_SECONDS

PACKAGE_ROOT = Path (__file__).resolve ().parent.parent.parent

sys.path.insert (0, str (PACKAGE_ROOT / "guide"))

from blocks import KIND_FILE, KIND_OUTPUT, KIND_RUN, KIND_SCRIPT, KIND_SERVE, SCRIPTS
from blocks import chapter_blocks, guide_chapters

pytestmark = [pytest.mark.e2e]

# the port of every service of the guide
GUIDE_PORT = 8080

RUN_SECONDS = 120

# the name of the repository in the folder of a reader, after the clone of the first chapter
REPOSITORY = "py-cerver"

NEEDS = re.compile (r"^<!-- guide-needs: ([\w ]+) -->$", re.MULTILINE)
NEED_MONGO = "mongo"

# a value of an output that changes in every run
ANY = "..."

LANGUAGE_JSON = "json"

CHAPTERS = guide_chapters ()

def mongo_answers () -> bool:
	"""Returns if the MongoDB of MONGO_URI answers."""
	result = False

	if (importlib.util.find_spec ("pymongo") and os.environ.get ("MONGO_URI")):
		from pymongo import MongoClient
		from pymongo.errors import PyMongoError

		try:
			MongoClient (os.environ["MONGO_URI"], serverSelectionTimeoutMS=1000).admin.command ("ping")
			result = True

		except PyMongoError:
			pass

	return result

def database_drop (name: str) -> None:
	"""Drops the database of a chapter, if there is a MongoDB."""
	if (mongo_answers ()):
		from pymongo import MongoClient

		MongoClient (os.environ["MONGO_URI"]).drop_database (name)

def need_missing (need: str) -> bool:
	"""Returns if something that a chapter needs is not here: MongoDB, or a package or a command by its name."""
	if (need == NEED_MONGO):
		result = not mongo_answers ()

	else:
		result = (importlib.util.find_spec (need) is None) and (shutil.which (need) is None)

	return result

def requirements_check (name: str, needs: list) -> None:
	"""Skips a test without what it needs, or fails when everything is required."""
	missing = [need for need in needs if (need_missing (need))]

	if (missing and os.environ.get ("GUIDE_TESTS_REQUIRE_ALL")):
		pytest.fail (f"{name} needs {', '.join (missing)} and GUIDE_TESTS_REQUIRE_ALL is set")

	if (missing):
		pytest.skip (f"{name} needs {', '.join (missing)}")

def chapter_requirements (chapter: Path) -> None:
	"""Checks what the chapter says that it needs."""
	found = NEEDS.search (chapter.read_text ())

	requirements_check (chapter.name, found.group (1).split () if (found) else [])

def matches (expected, actual) -> bool:
	"""Returns if a value is the one of the guide, where "..." is any value."""
	if (expected == ANY):
		result = True

	elif (isinstance (expected, dict) and isinstance (actual, dict)):
		result = (set (expected) == set (actual)) and all (matches (value, actual[key]) for key, value in expected.items ())

	elif (isinstance (expected, list) and isinstance (actual, list)):
		result = (len (expected) == len (actual)) and all (matches (*pair) for pair in zip (expected, actual))

	else:
		result = expected == actual

	return result

def output_check (block, written: str) -> None:
	"""Compares what a run wrote with the block of its output."""
	where = f"{block.chapter}:{block.line}"

	if (block.language == LANGUAGE_JSON):
		assert matches (json.loads (block.text), json.loads (written)), f"{where} got:\n{written}"

	else:
		assert block.text.strip () == written.strip (), f"{where} got:\n{written}"

def service_start (commands: str, folder: Path, environment: dict):
	"""Starts the service of a block in its own process group, with its output in a file like start ()."""
	log_file = tempfile.TemporaryFile ()

	process = subprocess.Popen (
		["bash", "-e", "-c", commands], cwd=folder, env=dict (os.environ, **environment),
		stdout=log_file, stderr=subprocess.STDOUT, start_new_session=True
	)
	process.log_file = log_file

	return process

def service_stop (process) -> None:
	"""Stops a service of a chapter with the signal of docker stop, and all that its command started."""
	if (process.poll () is None):
		os.killpg (process.pid, signal.SIGTERM)

	try:
		process.wait (timeout=STOP_SECONDS)

	except subprocess.TimeoutExpired:
		os.killpg (process.pid, signal.SIGKILL)
		process.wait ()

def port_wait_free () -> None:
	"""Waits until nothing listens on the port of the guide, the next service needs it."""
	for _ in range (STOP_SECONDS * 10):
		with socket.socket (socket.AF_INET, socket.SOCK_STREAM) as connection:
			connection.settimeout (POLL_SECONDS)
			if (connection.connect_ex ((SERVER_ADDRESS, GUIDE_PORT)) != 0):
				return

		time.sleep (POLL_SECONDS)

	pytest.fail (f"The port {GUIDE_PORT} is still taken, the next service would not be the one that answers")

def test_the_guide_has_chapters ():
	assert CHAPTERS

def test_every_script_of_the_guide_is_run_by_a_workflow ():
	"""A script of the guide runs in a step of a workflow, with a shell that fails when the script is not found."""
	workflows = "".join (path.read_text () for path in (PACKAGE_ROOT / ".github" / "workflows").glob ("*.yml"))
	found = {block.name for chapter in CHAPTERS for block in chapter_blocks (chapter) if (block.kind == KIND_SCRIPT)}

	assert found == set (SCRIPTS)

	# from a file: through a pipe, a command of a script that reads its input would take the rest of it
	for name in ("mongo", "image", "deploy"):
		assert f'python3 guide/blocks.py script {name} > "${{RUNNER_TEMP}}/{name}.sh" && bash -e "${{RUNNER_TEMP}}/{name}.sh"' in workflows, name

	assert 'python3 guide/blocks.py script ${{ matrix.script }} > "${RUNNER_TEMP}/guide.sh"' in workflows
	assert "script: ['install', 'sources']" in workflows
	assert not [line for line in workflows.split ("\n") if (("blocks.py script" in line) and (" | " in line))]

def test_the_guide_installs_this_version ():
	"""The package and the repository of the first chapter are the ones of the version that has this guide."""
	version = (PACKAGE_ROOT / "version.txt").read_text ().strip ()
	install = (PACKAGE_ROOT / "guide" / "01-install.md").read_text ()

	assert install.count (f"VERSION={version}\n") == 2, f"The first chapter does not install the {version}"

def test_the_guide_renames_every_name_that_went_away ():
	"""The names of the chapter that updates a service of the 1.1: the old ones are gone, and the new ones exist."""
	chapter = PACKAGE_ROOT / "guide" / "09-from-pycerver-1.1.md"
	script = next (block.text for block in chapter_blocks (chapter) if (block.name == "rename.py"))

	names = {"__name__": "rename"}
	exec (script, names)

	assert len (names["NAMES"]) == 11

	entries = (PACKAGE_ROOT / "incompatibilities.md").read_text ().split ("\n## ")
	entry = next (text for text in entries if (text.startswith ("1.2 (")))

	for old, new in names["NAMES"].items ():
		assert not hasattr (cerver.http, old), f"{old} is still in the package"
		assert hasattr (cerver.http, new), f"{new} is not in the package"

		# the table of the chapter and the incompatibilities have it too
		assert re.search (rf"^\| `{old}(?: \(\))?` \| `{new}(?: \(\))?` \|$", chapter.read_text (), re.MULTILINE), old
		assert f"`{old}`" in entry, old

@pytest.mark.parametrize ("chapter", CHAPTERS, ids=lambda chapter: chapter.name)
def test_every_block_has_how_it_runs (chapter):
	errors = [f"{block.chapter}:{block.line} {block.error ()}" for block in chapter_blocks (chapter) if (block.error ())]

	assert not errors, "\n".join (errors)

@pytest.mark.parametrize ("chapter", CHAPTERS, ids=lambda chapter: chapter.name)
def test_an_output_follows_its_run (chapter):
	previous = None
	for block in chapter_blocks (chapter):
		if (block.kind == KIND_OUTPUT):
			assert previous == KIND_RUN, f"{block.chapter}:{block.line} is the output of no run"

		previous = block.kind

@pytest.mark.parametrize ("chapter", CHAPTERS, ids=lambda chapter: chapter.name)
def test_chapter (chapter, tmp_path):
	blocks = [block for block in chapter_blocks (chapter) if (block.kind != KIND_SCRIPT)]
	if (not blocks):
		pytest.skip (f"{chapter.name} only has steps of scripts, run with guide/blocks.py")

	chapter_requirements (chapter)

	(tmp_path / REPOSITORY).symlink_to (PACKAGE_ROOT)

	# the services of the chapter use a database of their own in the MongoDB of the run
	# and nothing that the image of the tests sets and a reader does not have
	environment = {
		"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "", "HOME": str (tmp_path),
		"MONGO_DATABASE": f"guide_{secrets.token_hex (4)}"
	}
	service, written = None, ""

	try:
		for block in blocks:
			where = f"{block.chapter}:{block.line}"

			if (block.kind == KIND_FILE):
				target = tmp_path / block.name
				target.parent.mkdir (parents=True, exist_ok=True)
				target.write_text (block.text)

			elif (block.kind == KIND_SERVE):
				if (service is not None):
					service_stop (service)
					port_wait_free ()

				service = service_start (block.text, tmp_path, environment)

				assert wait_listening (service, GUIDE_PORT), f"{where} did not listen:\n{output (service)}"

			elif (block.kind == KIND_RUN):
				result = subprocess.run (
					["bash", "-e", "-o", "pipefail", "-c", block.text], cwd=tmp_path, env=dict (os.environ, **environment),
					capture_output=True, text=True, timeout=RUN_SECONDS
				)

				log = output (service) if (service is not None) else ""
				assert result.returncode == 0, f"{where} ended with {result.returncode}:\n{result.stdout}\n{result.stderr}\n{log}"

				written = result.stdout

			elif (block.kind == KIND_OUTPUT):
				output_check (block, written)

	finally:
		if (service is not None):
			service_stop (service)
			port_wait_free ()

		database_drop (environment["MONGO_DATABASE"])

def test_the_service_of_the_guide ():
	"""The tests of the complete service that the guide builds, against the MongoDB of the run."""
	requirements_check ("examples/service", [NEED_MONGO, "pymongo"])

	result = subprocess.run (
		[sys.executable, "-m", "pytest", "-q"], cwd=PACKAGE_ROOT / "examples" / "service" / "tests",
		env=dict (os.environ, SERVICE_TESTS_REQUIRE_MONGO="1"),
		capture_output=True, text=True, errors="replace", timeout=RUN_SECONDS
	)

	assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
