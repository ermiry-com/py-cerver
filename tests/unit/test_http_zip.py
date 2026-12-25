"""Unit tests for the pieces of a ZIP of more than 4 GiB, over a sparse file that uses no disk."""

import os
import pytest
import struct
import zipfile

from cerver.http.responses.stream import zip_pieces

pytestmark = [pytest.mark.unit, pytest.mark.slow]

FOUR_GIGABYTES = 1 << 32

# the signature and the fixed part of the end of the ZIP64 directory
ZIP64_END = b"PK\x06\x06"

class TestZip64:

	def test_a_file_of_more_than_four_gigabytes (self, tmp_path):
		path = tmp_path / "big"
		with open (path, "wb") as file:
			os.truncate (file.fileno (), FOUR_GIGABYTES + 1)

		size = 0
		last = b""
		for piece in zip_pieces ([("big", path), ("small", b"content")], zipfile.ZIP_STORED):
			size += len (piece)
			last = piece

		assert size > FOUR_GIGABYTES

		end = last.index (ZIP64_END)
		n_entries, directory_size, directory_offset = struct.unpack ("<QQQ", last[end + 32:end + 56])

		assert n_entries == 2
		assert directory_offset > FOUR_GIGABYTES
		assert directory_offset + directory_size + len (last) - end == size
