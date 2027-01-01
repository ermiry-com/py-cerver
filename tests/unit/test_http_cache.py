"""The scope of a cache as C calls it, without a cerver."""

import pytest

from cerver.http import cache

ADDRESS = 42

@pytest.fixture
def parts (monkeypatch):
	"""The parts that C gets, instead of adding them to a key."""
	added = []
	monkeypatch.setattr (cache, "http_cache_key_add", lambda address, data, length: added.append ((address, data, length)))
	monkeypatch.setattr (cache, "callback_failed", lambda error: None)
	return added

def test_a_scope_that_says_yes_leaves_its_key_as_it_was (parts):
	def scope (http_receive, request, key):
		key.add ("tacos")
		return True

	assert cache.http_cache_scope (scope) (1, 2, ADDRESS) is True
	assert parts == [(ADDRESS, b"tacos", 5)]

@pytest.mark.parametrize ("ends", (ValueError, SystemExit, KeyboardInterrupt))
def test_a_scope_that_raises_ends_its_key (parts, ends):
	def scope (http_receive, request, key):
		key.add ("tacos")
		raise ends ()

	assert cache.http_cache_scope (scope) (1, 2, ADDRESS) is False

	# the part that C refuses is the last one: with half of a key, nobody gets the answer of another one
	assert parts == [(ADDRESS, b"tacos", 5), (ADDRESS, None, 0)]

def test_a_scope_that_does_not_return_a_bool_ends_its_key (parts):
	assert cache.http_cache_scope (lambda http_receive, request, key: 1) (1, 2, ADDRESS) is False
	assert parts == [(ADDRESS, None, 0)]
