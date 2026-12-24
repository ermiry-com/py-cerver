"""Unit tests for http/decorators.py - the callbacks that cerver keeps.

A ctypes callback must live as long as the cerver that calls it, so every one that goes
through the package is kept, also the ones that already were callbacks.

Bugs these tests fixed:
- a function that already was a HttpHandler was returned without keeping it, so a handler
  created in a scope that ended was freed while the cerver still held its address
- HttpGroup.create () created the group of cerver before it checked its root, so a root
  without its handler left an orphan group in the cerver
"""

import gc
import pytest
from unittest.mock import patch

from cerver import CERVER_LISTENER_MAIN
from cerver.http import HttpAfterMiddleware
from cerver.http import HttpBeforeMiddleware
from cerver.http import HttpHandler
from cerver.http import HTTP2_PRIORITY_DEFAULT_URGENCY
from cerver.http import HTTP2_PRIORITY_URGENCIES
from cerver.http import REQUEST_METHOD_GET
from cerver.http import decorators
from cerver.http.decorators import HttpGroup
from cerver.http.decorators import http_after_middleware
from cerver.http.decorators import http_before_middleware
from cerver.http.decorators import http_callbacks
from cerver.http.decorators import http_endpoint_configure
from cerver.http.decorators import http_group
from cerver.http.decorators import http_group_root_check
from cerver.http.decorators import http_handler

pytestmark = [pytest.mark.unit]

def _handler (http_receive, request):
	return None

def _middleware (http_receive, request):
	return 0

class TestCallbacks:

	def test_function_is_wrapped_and_kept (self):
		handler = http_handler (_handler)

		assert isinstance (handler, HttpHandler)
		assert http_callbacks[id (handler)] is handler

	def test_existing_handler_is_kept (self):
		def scoped ():
			return HttpHandler (_handler)

		handler = http_handler (scoped ())
		handler_id = id (handler)
		del handler
		gc.collect ()

		assert isinstance (http_callbacks[handler_id], HttpHandler)

	def test_a_callback_is_kept_once (self):
		handler = http_handler (_handler)
		size = len (http_callbacks)

		assert http_handler (handler) is handler
		assert len (http_callbacks) == size

	def test_middlewares (self):
		assert isinstance (http_before_middleware (_middleware), HttpBeforeMiddleware)
		assert isinstance (http_after_middleware (_handler), HttpAfterMiddleware)

class TestGroupRoot:

	def test_root_with_method_and_handler (self):
		http_group_root_check (REQUEST_METHOD_GET, _handler)
		http_group_root_check (None, None)

	@pytest.mark.parametrize ("method, handler", [(REQUEST_METHOD_GET, None), (None, _handler)])
	def test_root_without_one_of_them (self, method, handler):
		with pytest.raises (ValueError):
			http_group_root_check (method, handler)

	def test_create_checks_the_root_before_the_group (self):
		with patch.object (decorators, "http_cerver_group_create") as group_create:
			with pytest.raises (ValueError):
				HttpGroup.create (None, "api", REQUEST_METHOD_GET)

		group_create.assert_not_called ()

	def test_group_that_cerver_did_not_create_raises (self):
		with pytest.raises (ValueError):
			HttpGroup.create (None, "api")

class TestGroupListener:

	@pytest.fixture
	def calls (self):
		"""The order in which cerver creates a group, sets its listener and adds its root."""
		order = []

		def record (name, result):
			def function (*args):
				order.append ((name, *args[:2]))
				return result

			return function

		with (
			patch.object (decorators, "http_cerver_group_create", record ("create", 1)),
			patch.object (decorators, "http_group_create", record ("subgroup", 2)),
			patch.object (decorators, "http_group_set_listener", record ("listener", None)),
			patch.object (decorators, "http_group_root_add", record ("root", None))
		):
			yield order

	@pytest.mark.parametrize ("create", [HttpGroup.create, http_group])
	def test_listener_is_set_before_the_root (self, calls, create):
		create (None, "api", REQUEST_METHOD_GET, _handler, listener=3)

		assert calls == [("create", None, b"api"), ("listener", 1, 3), ("root", 1, REQUEST_METHOD_GET)]

	def test_listener_of_a_subgroup (self, calls):
		HttpGroup (1).subgroup ("items", listener=4)

		assert calls == [("subgroup", 1, b"items"), ("listener", 2, 4)]

	# the main listener is 0, it is not the same as no listener
	def test_main_listener_is_set (self, calls):
		HttpGroup.create (None, "api", listener=CERVER_LISTENER_MAIN)

		assert ("listener", 1, CERVER_LISTENER_MAIN) in calls

	def test_group_without_a_listener_inherits_it (self, calls):
		HttpGroup.create (None, "api").subgroup ("items")

		assert calls == [("create", None, b"api"), ("subgroup", 1, b"items")]

class TestEndpointPriority:

	@pytest.fixture
	def priorities (self):
		"""The priorities that an endpoint got."""
		with patch.object (decorators, "http_endpoint_set_priority") as setter:
			yield setter

	# the urgency 0 is the most urgent one, it is not the same as no urgency
	@pytest.mark.parametrize ("settings, expected", [
		({"urgency": 0}, (0, False)),
		({"urgency": HTTP2_PRIORITY_URGENCIES - 1, "incremental": True}, (HTTP2_PRIORITY_URGENCIES - 1, True)),
		({"incremental": True}, (HTTP2_PRIORITY_DEFAULT_URGENCY, True)),
		({"incremental": False}, (HTTP2_PRIORITY_DEFAULT_URGENCY, False))
	])
	def test_priority_is_set (self, priorities, settings, expected):
		http_endpoint_configure (1, **settings)

		priorities.assert_called_once_with (1, *expected)

	def test_endpoint_without_a_priority_inherits_it (self, priorities):
		http_endpoint_configure (1)

		priorities.assert_not_called ()

	# cerver ignores them, and 256 would be 0 in its argument of one byte
	@pytest.mark.parametrize ("urgency", [-1, HTTP2_PRIORITY_URGENCIES, 256])
	def test_urgency_out_of_its_range_raises (self, priorities, urgency):
		with patch.object (decorators, "http_endpoint_set_etag") as etag_set:
			with pytest.raises (ValueError):
				http_endpoint_configure (1, urgency=urgency, etag=True)

		etag_set.assert_not_called ()
		priorities.assert_not_called ()
