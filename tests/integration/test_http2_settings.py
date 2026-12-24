"""The settings of HTTP/2 of a real HTTP cerver (cerver 2.1b-26), created and never started: a cerver serves it only
when it is asked to, its settings are copied and checked, and its stats are zero before it starts.
"""

import pytest

from cerver import cerver_create_web, cerver_teardown
from cerver.http import http_cerver_get
from cerver.http import Http2Stats
from cerver.http import http_cerver_set_http2, http_cerver_get_http2
from cerver.http import http_cerver_set_http2_settings, http_cerver_get_http2_settings
from cerver.http import http2_settings, http2_stats
from cerver.http import HTTP2_FRAME_DEFAULT_MAX_SIZE, HTTP2_FRAME_MAX_SIZE, HTTP2_WINDOW_MAX_SIZE
from cerver.http import HTTP2_HPACK_MAX_TABLE_SIZE

pytestmark = [pytest.mark.integration]

CERVER_NAME = b"pycerver-http2-test"
CERVER_PORT = 5994
CERVER_CONNECTION_QUEUE = 4

MAX_CONCURRENT_STREAMS = 16
INITIAL_WINDOW_SIZE = 1 << 20
MAX_FRAME_SIZE = 1 << 15
HEADER_TABLE_SIZE = 1 << 10
MAX_HEADER_LIST_SIZE = 1 << 12
SETTINGS_TIMEOUT = 2
ABUSE_WINDOW = 4
MAX_RESETS = 8
MAX_CONTROL_FRAMES = 64
MAX_BUFFERED_SIZE = 1 << 33
MAX_STREAM_OUTPUT = 1 << 14
MAX_OUTPUT = 1 << 16
GOAWAY_TIMEOUT = 256

@pytest.fixture
def http_cerver ():
	cerver = cerver_create_web (CERVER_NAME, CERVER_PORT, CERVER_CONNECTION_QUEUE)

	yield http_cerver_get (cerver)

	cerver_teardown (cerver)

def _settings ():
	settings = http2_settings ()

	settings.max_concurrent_streams = MAX_CONCURRENT_STREAMS
	settings.initial_window_size = INITIAL_WINDOW_SIZE
	settings.max_frame_size = MAX_FRAME_SIZE
	settings.header_table_size = HEADER_TABLE_SIZE
	settings.max_header_list_size = MAX_HEADER_LIST_SIZE
	settings.settings_timeout = SETTINGS_TIMEOUT
	settings.abuse_window = ABUSE_WINDOW
	settings.max_resets = MAX_RESETS
	settings.max_control_frames = MAX_CONTROL_FRAMES
	settings.max_buffered_size = MAX_BUFFERED_SIZE
	settings.max_stream_output = MAX_STREAM_OUTPUT
	settings.max_output = MAX_OUTPUT
	settings.goaway_timeout = GOAWAY_TIMEOUT

	return settings

def _fields (settings) -> dict:
	return {name: getattr (settings, name) for name, _ in type (settings)._fields_}

class TestHttp2:

	def test_a_cerver_does_not_serve_it_by_default (self, http_cerver):
		assert not http_cerver_get_http2 (http_cerver)
		assert http2_settings (http_cerver) is None
		assert not http_cerver_get_http2_settings (http_cerver)

	def test_enable_with_the_default_settings (self, http_cerver):
		assert http_cerver_set_http2 (http_cerver, True) == 0
		assert http_cerver_get_http2 (http_cerver)

		assert _fields (http2_settings (http_cerver)) == _fields (http2_settings ())

	def test_enable_twice_keeps_the_settings (self, http_cerver):
		http_cerver_set_http2 (http_cerver, True)
		http_cerver_set_http2_settings (http_cerver, _settings ())

		assert http_cerver_set_http2 (http_cerver, True) == 0
		assert http2_settings (http_cerver).max_concurrent_streams == MAX_CONCURRENT_STREAMS

	def test_disable (self, http_cerver):
		http_cerver_set_http2 (http_cerver, True)

		assert http_cerver_set_http2 (http_cerver, False) == 0
		assert not http_cerver_get_http2 (http_cerver)
		assert http2_settings (http_cerver) is None

	def test_settings_round_trip (self, http_cerver):
		http_cerver_set_http2 (http_cerver, True)
		settings = _settings ()

		assert http_cerver_set_http2_settings (http_cerver, settings) == 0
		assert _fields (http2_settings (http_cerver)) == _fields (settings)

		# the cerver keeps a copy
		settings.max_resets = MAX_RESETS + 1
		assert http2_settings (http_cerver).max_resets == MAX_RESETS

	def test_settings_need_http2 (self, http_cerver):
		assert http_cerver_set_http2_settings (http_cerver, _settings ()) == 1

	@pytest.mark.parametrize ("name, value", [
		("max_concurrent_streams", 0),
		("initial_window_size", HTTP2_WINDOW_MAX_SIZE + 1),
		("max_frame_size", HTTP2_FRAME_DEFAULT_MAX_SIZE - 1),
		("max_frame_size", HTTP2_FRAME_MAX_SIZE + 1),
		("header_table_size", HTTP2_HPACK_MAX_TABLE_SIZE + 1),
		("abuse_window", 0),
		("max_stream_output", 0),
		("max_output", 0)
	])
	def test_invalid_settings_are_rejected (self, http_cerver, name, value):
		http_cerver_set_http2 (http_cerver, True)
		settings = _settings ()
		setattr (settings, name, value)

		assert http_cerver_set_http2_settings (http_cerver, settings) == 1
		assert _fields (http2_settings (http_cerver)) == _fields (http2_settings ())

	@pytest.mark.parametrize ("name, value", [
		("initial_window_size", HTTP2_WINDOW_MAX_SIZE),
		("max_frame_size", HTTP2_FRAME_MAX_SIZE),
		("header_table_size", 0),
		("settings_timeout", 0),
		("max_buffered_size", 0),
		("goaway_timeout", 0)
	])
	def test_the_limits_are_taken (self, http_cerver, name, value):
		http_cerver_set_http2 (http_cerver, True)
		settings = _settings ()
		setattr (settings, name, value)

		assert http_cerver_set_http2_settings (http_cerver, settings) == 0
		assert getattr (http2_settings (http_cerver), name) == value

	def test_stats_are_zero_before_the_start (self, http_cerver):
		assert _fields (http2_stats (http_cerver)) == _fields (Http2Stats ())

		http_cerver_set_http2 (http_cerver, True)
		assert _fields (http2_stats (http_cerver)) == _fields (Http2Stats ())
