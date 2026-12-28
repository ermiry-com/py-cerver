"""The part of the package in C, what is of all the package is in pyproject.toml."""

import os

from setuptools import Extension
from setuptools import setup

# the headers of cerver, that the extension is compiled with but not linked: it uses the library that is loaded
CERVER_INCLUDE = os.environ.get ("CERVER_INCLUDE", "/usr/local/include")

setup (
	ext_modules=[
		Extension (
			"cerver.native", ["cerver/native.c"],
			include_dirs=[CERVER_INCLUDE], define_macros=[("_GNU_SOURCE", None)]
		)
	]
)
