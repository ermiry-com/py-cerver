"""Marks the package as one of a platform when it brings its compiled libcerver."""

import os

from setuptools import setup
from setuptools.dist import Distribution

BUNDLED_LIBRARY = os.path.join ("cerver", "bundled", "libcerver.so")

class PlatformDistribution (Distribution):
	"""A distribution that is not pure when the library is in the tree."""

	def has_ext_modules (self) -> bool:
		return os.path.isfile (BUNDLED_LIBRARY)

setup (distclass=PlatformDistribution)
