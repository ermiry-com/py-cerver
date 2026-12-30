"""The blocks of code of the guide, and what runs each one.

Every fenced block of a chapter has a comment above it that says how it is run:

	<!-- guide: file app.py -->      the block is written to a file of the folder of the chapter
	<!-- guide: serve -->            a command that starts a service, stopped when the chapter ends or another one starts
	<!-- guide: run -->              commands that end with 0
	<!-- guide: output -->           what the last command of the run above writes; a "..." value matches any one
	<!-- guide: script install -->   a step of a script that runs outside of the tests image, see below

A block without its comment is an error: the tests of the guide (tests/e2e/test_guide.py) fail, so
there is no block that nobody runs. The steps of a script run where the tests image can not, like
a clean container or a host with Docker:

	python3 guide/blocks.py script install > install.sh
	docker run --rm -v "$PWD/install.sh:/install.sh:ro" python:3.14-slim bash -e /install.sh

A script runs from its file, not through a pipe: one of its commands could read the rest of it as its input.

The scripts of the guide are install and sources (a clean container, when a release or a pre-release is published: the workflow of
the guide), and mongo, image and deploy (a host with Docker, in the tests workflow).
"""

import re
import sys
from pathlib import Path

GUIDE = Path (__file__).resolve ().parent

KIND_FILE = "file"
KIND_SERVE = "serve"
KIND_RUN = "run"
KIND_OUTPUT = "output"
KIND_SCRIPT = "script"

# the scripts that the workflows run: install and sources after a release, the others in every pull request
SCRIPTS = ("install", "sources", "mongo", "image", "deploy")

# the kinds that need a name: the one of a file, or the one of a script
NAMED_KINDS = (KIND_FILE, KIND_SCRIPT)
KINDS = (KIND_FILE, KIND_SERVE, KIND_RUN, KIND_OUTPUT, KIND_SCRIPT)

MARK = re.compile (r"^<!-- guide: (\w+)(?: (\S+))? -->$")
FENCE = "```"

class GuideBlock:
	"""A block of code of a chapter.

	Attributes:
		chapter: The name of the file of its chapter.
		line: The line of its fence.
		language: What its fence says, like "python".
		kind: A KIND_* value, None for a block without its comment.
		name: The file or the script of the kinds that have one.
		text: Its lines.
	"""

	def __init__ (self, chapter: str, line: int, language: str, mark: re.Match | None):
		self.chapter = chapter
		self.line = line
		self.language = language
		self.kind = mark.group (1) if (mark) else None
		self.name = mark.group (2) if (mark) else None
		self.text = ""

	def error (self) -> str | None:
		"""Returns why the block can not be run, None when it can."""
		result = None

		if (self.kind is None):
			result = "it has no <!-- guide: ... --> comment above it"

		elif (self.kind not in KINDS):
			result = f"{self.kind} is not a kind of block"

		elif ((self.kind in NAMED_KINDS) != (self.name is not None)):
			result = f"a {self.kind} block {'needs' if (self.kind in NAMED_KINDS) else 'does not have'} a name"

		elif ((self.kind == KIND_SCRIPT) and (self.name not in SCRIPTS)):
			result = f"no workflow runs the script {self.name}"

		elif (self.language.startswith (" ") or (not self.language)):
			result = "it has no language"

		return result

def chapter_blocks (chapter: Path) -> list:
	"""Returns the blocks of a chapter in their order."""
	blocks = []
	block, mark = None, None

	for number, line in enumerate (chapter.read_text ().splitlines (), 1):
		if (block is not None):
			if (line.strip () == FENCE):
				blocks.append (block)
				block = None

			else:
				block.text += f"{line}\n"

		elif (line.startswith (FENCE)):
			block = GuideBlock (chapter.name, number, line[len (FENCE):].strip (), mark)
			mark = None

		elif (line.strip ()):
			# the comment is right above its block, only blank lines between them
			mark = MARK.match (line.strip ())

	if (block is not None):
		raise ValueError (f"{chapter.name}:{block.line} is a block that never ends, the ones after it would not be seen")

	return blocks

def guide_chapters () -> list:
	"""Returns the chapters of the guide in the order that they are read."""
	return sorted (GUIDE.glob ("[0-9]*.md"))

def guide_script (name: str) -> str:
	"""Returns the steps of a script of the guide, from every chapter and in their order."""
	return "".join (
		block.text
		for chapter in guide_chapters () for block in chapter_blocks (chapter)
		if ((block.kind == KIND_SCRIPT) and (block.name == name))
	)

def main () -> int:
	if ((len (sys.argv) != 3) or (sys.argv[1] != KIND_SCRIPT)):
		sys.exit ("usage: python3 guide/blocks.py script <name>")

	script = guide_script (sys.argv[2])
	if (not script):
		sys.exit (f"The guide has no steps of the script {sys.argv[2]}")

	sys.stdout.write (script)

	return 0

if (__name__ == "__main__"):
	sys.exit (main ())
