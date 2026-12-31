"""The JSON of http_json, with the encoder that all the responses share."""

import json
import pytest
import threading

from hypothesis import given
from hypothesis import strategies

from cerver.http.results import http_json_encode

THREADS = 8
ROUNDS = 200

VALUES = strategies.recursive (
	strategies.none () | strategies.booleans () | strategies.integers () | strategies.floats (allow_nan=False, allow_infinity=False) | strategies.text (),
	lambda children: strategies.lists (children) | strategies.dictionaries (strategies.text () | strategies.integers (), children)
)

@given (value=VALUES)
def test_it_is_the_text_of_json_dumps (value):
	assert http_json_encode (value) == json.dumps (value, allow_nan=False)

@pytest.mark.parametrize ("value", (float ("nan"), float ("inf"), {"deep": [float ("-inf")]}))
def test_a_number_that_json_does_not_have_is_an_error (value):
	with pytest.raises (ValueError):
		http_json_encode (value)

def test_a_failed_value_leaves_nothing_for_the_next_one ():
	circular = []
	circular.append (circular)

	for value, error in ((circular, ValueError), ({"value": object ()}, TypeError), ([float ("nan")], ValueError)):
		with pytest.raises (error):
			http_json_encode (value)

		assert http_json_encode ({"after": [1, "ñandú"]}) == json.dumps ({"after": [1, "ñandú"]})

def test_many_threads_encode_at_once ():
	failures = []

	def encode (number: int) -> None:
		value = {"number": number, "items": [{"id": index, "name": f"{number}-{index}"} for index in range (50)]}
		expected = json.dumps (value)
		failures.extend (number for _ in range (ROUNDS) if (http_json_encode (value) != expected))

	threads = [threading.Thread (target=encode, args=(number, )) for number in range (THREADS)]
	for thread in threads:
		thread.start ()

	for thread in threads:
		thread.join ()

	assert not failures
