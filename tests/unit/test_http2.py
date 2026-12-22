"""The bindings of HTTP/2 (cerver 2.1b-26) that do not need a cerver: the default settings, the frames, the
streams and their windows, the Huffman code, HPACK, the fields of a request and the writer of the bridge.

The values of the RFCs are the ones of their examples: RFC 7541 Appendix C for the integers, the Huffman code and
the static table.
"""

import ctypes
import pytest

from hypothesis import given
from hypothesis import strategies

from cerver.http import http2

from probes import PROBE_VALUES, PROBE_CONSTANT

pytestmark = [pytest.mark.unit]

C_CONSTANTS = PROBE_VALUES[PROBE_CONSTANT]

# RFC 7541 Appendix C.4.1, the Huffman code of the authority of the first request
RFC_AUTHORITY = b"www.example.com"
RFC_AUTHORITY_HUFFMAN = bytes.fromhex ("f1e3c2e5f23a6ba0ab90f4ff")

# the code of "a" is 00011 (RFC 7541 Appendix B), padded with the ones of the end of string, or with zeros
SYMBOL = b"a"
SYMBOL_HUFFMAN = bytes ([0b00011111])
SYMBOL_ZERO_PADDING = bytes ([0b00011000])

# RFC 7541 Appendix C.1: 10 and 1337 with a prefix of 5 bits, and 42 with a prefix of 8 bits
INTEGER_PREFIX_BITS = 5
INTEGER_FULL_PREFIX_BITS = 8
INTEGER_SMALL = 10
INTEGER_SMALL_BYTES = bytes ([0x0a])
INTEGER_LARGE = 1337
INTEGER_LARGE_BYTES = bytes ([0x1f, 0x9a, 0x0a])
INTEGER_FULL = 42
INTEGER_FULL_BYTES = bytes ([0x2a])

# the index of :method GET in the static table (RFC 7541 Appendix A)
STATIC_METHOD_GET = 2

# a frame header of a HEADERS frame of 258 bytes, with END_STREAM and END_HEADERS, in stream 3
FRAME_LENGTH = 258
FRAME_STREAM = 3
FRAME_BYTES = bytes ([0x00, 0x01, 0x02, 0x01, 0x05, 0x00, 0x00, 0x00, 0x03])

# a type of an extension
FRAME_UNKNOWN_TYPE = 0xfa

# a value out of every table of names
OUT_OF_TABLE = 0xff

SETTING_VALUE = 1 << 20

# an encoder and a decoder of the default table size
TABLE_SIZE = 4096

REQUEST_FIELDS = [
	(b":method", b"GET"), (b":scheme", b"http"), (b":path", b"/api/h2?a=1"), (b":authority", b"localhost"),
	(b"user-agent", b"pycerver"), (b"authorization", b"Bearer token", True)
]

POST_BODY = b"hello"

class TestSettings:

	def test_defaults_are_the_ones_of_c (self):
		settings = http2.http2_settings ()

		assert settings.max_concurrent_streams == C_CONSTANTS["HTTP2_DEFAULT_MAX_CONCURRENT_STREAMS"]
		assert settings.initial_window_size == C_CONSTANTS["HTTP2_WINDOW_DEFAULT_SIZE"]
		assert settings.max_frame_size == C_CONSTANTS["HTTP2_FRAME_DEFAULT_MAX_SIZE"]
		assert settings.header_table_size == C_CONSTANTS["HTTP2_HPACK_DEFAULT_TABLE_SIZE"]
		assert settings.max_header_list_size == C_CONSTANTS["HTTP2_DEFAULT_MAX_HEADER_LIST_SIZE"]
		assert settings.max_request_size == C_CONSTANTS["HTTP2_DEFAULT_MAX_REQUEST_SIZE"]
		assert settings.settings_timeout == C_CONSTANTS["HTTP2_DEFAULT_SETTINGS_TIMEOUT"]
		assert settings.abuse_window == C_CONSTANTS["HTTP2_DEFAULT_ABUSE_WINDOW"]
		assert settings.max_resets == C_CONSTANTS["HTTP2_DEFAULT_MAX_RESETS"]
		assert settings.max_control_frames == C_CONSTANTS["HTTP2_DEFAULT_MAX_CONTROL_FRAMES"]

	def test_init_of_a_null_settings_does_nothing (self):
		http2.http2_settings_init (None)

	def test_a_null_cerver (self):
		assert not http2.http_cerver_get_http2 (None)
		assert http2.http_cerver_set_http2 (None, True) == 1
		assert not http2.http_cerver_get_http2_settings (None)
		assert http2.http_cerver_set_http2_settings (None, http2.http2_settings ()) == 1

	def test_the_stats_of_a_null_cerver_are_zero (self):
		stats = http2.http2_stats (None)
		assert all (getattr (stats, name) == 0 for name, _ in http2.Http2Stats._fields_)

class TestFrames:

	def test_header_write (self):
		flags = http2.HTTP2_FRAME_FLAG_END_STREAM | http2.HTTP2_FRAME_FLAG_END_HEADERS
		assert http2.http2_frame_header (FRAME_LENGTH, http2.HTTP2_FRAME_TYPE_HEADERS, flags, FRAME_STREAM) == FRAME_BYTES

	def test_header_read (self):
		frame = http2.http2_frame_header_parse (FRAME_BYTES)

		assert (frame.length, frame.type, frame.stream_id) == (FRAME_LENGTH, http2.HTTP2_FRAME_TYPE_HEADERS, FRAME_STREAM)
		assert frame.flags == (http2.HTTP2_FRAME_FLAG_END_STREAM | http2.HTTP2_FRAME_FLAG_END_HEADERS)

	def test_the_reserved_bit_is_ignored (self):
		reserved = FRAME_BYTES[:5] + bytes ([0x80]) + FRAME_BYTES[6:]
		assert http2.http2_frame_header_parse (reserved).stream_id == FRAME_STREAM

	def test_a_short_header (self):
		assert http2.http2_frame_header_parse (FRAME_BYTES[:-1]) is None

	@pytest.mark.parametrize ("frame_type, flags, stream_id, length, error", [
		(http2.HTTP2_FRAME_TYPE_DATA, 0, 1, 16, http2.HTTP2_ERROR_NO_ERROR),
		(http2.HTTP2_FRAME_TYPE_DATA, 0, 0, 16, http2.HTTP2_ERROR_PROTOCOL_ERROR),
		(http2.HTTP2_FRAME_TYPE_DATA, 0, 1, http2.HTTP2_FRAME_DEFAULT_MAX_SIZE + 1, http2.HTTP2_ERROR_FRAME_SIZE_ERROR),
		(http2.HTTP2_FRAME_TYPE_SETTINGS, 0, 1, 0, http2.HTTP2_ERROR_PROTOCOL_ERROR),
		(http2.HTTP2_FRAME_TYPE_SETTINGS, 0, 0, 7, http2.HTTP2_ERROR_FRAME_SIZE_ERROR),
		(http2.HTTP2_FRAME_TYPE_SETTINGS, http2.HTTP2_FRAME_FLAG_ACK, 0, 6, http2.HTTP2_ERROR_FRAME_SIZE_ERROR),
		(http2.HTTP2_FRAME_TYPE_PING, 0, 0, 7, http2.HTTP2_ERROR_FRAME_SIZE_ERROR),
		(http2.HTTP2_FRAME_TYPE_PING, 0, 0, http2.HTTP2_FRAME_PING_SIZE, http2.HTTP2_ERROR_NO_ERROR),
		(http2.HTTP2_FRAME_TYPE_WINDOW_UPDATE, 0, 0, http2.HTTP2_FRAME_WORD_SIZE, http2.HTTP2_ERROR_NO_ERROR),
		(FRAME_UNKNOWN_TYPE, 0, 0, 16, http2.HTTP2_ERROR_NO_ERROR)
	])
	def test_check (self, frame_type, flags, stream_id, length, error):
		frame = http2.Http2Frame (length, frame_type, flags, stream_id)
		assert http2.http2_frame_check (frame, http2.HTTP2_FRAME_DEFAULT_MAX_SIZE) == error

	def test_a_priority_of_another_size_is_an_error_of_its_stream (self):
		frame = http2.Http2Frame (http2.HTTP2_FRAME_WORD_SIZE, http2.HTTP2_FRAME_TYPE_PRIORITY, 0, FRAME_STREAM)

		assert http2.http2_frame_check (frame, http2.HTTP2_FRAME_DEFAULT_MAX_SIZE) == http2.HTTP2_ERROR_FRAME_SIZE_ERROR
		assert http2.http2_frame_error_is_of_stream (frame)

		frame.type = http2.HTTP2_FRAME_TYPE_RST_STREAM
		assert not http2.http2_frame_error_is_of_stream (frame)

	def test_the_data_of_a_padded_frame (self):
		padding = 3
		payload = bytes ([padding]) + POST_BODY + bytes (padding)
		frame = http2.Http2Frame (len (payload), http2.HTTP2_FRAME_TYPE_DATA, http2.HTTP2_FRAME_FLAG_PADDED, 1)

		data = ctypes.c_void_p ()
		length = ctypes.c_size_t ()
		assert http2.http2_frame_data (frame, payload, ctypes.byref (data), ctypes.byref (length))
		assert ctypes.string_at (data.value, length.value) == POST_BODY

	def test_a_padding_longer_than_the_frame (self):
		payload = bytes ([len (POST_BODY) + 1]) + POST_BODY
		frame = http2.Http2Frame (len (payload), http2.HTTP2_FRAME_TYPE_DATA, http2.HTTP2_FRAME_FLAG_PADDED, 1)

		data = ctypes.c_void_p ()
		length = ctypes.c_size_t ()
		assert not http2.http2_frame_data (frame, payload, ctypes.byref (data), ctypes.byref (length))

	def test_word (self):
		output = ctypes.create_string_buffer (http2.HTTP2_FRAME_WORD_SIZE)
		http2.http2_frame_word_write (output, http2.HTTP2_STREAM_ID_MAX)

		assert output.raw == bytes ([0x7f, 0xff, 0xff, 0xff])
		assert http2.http2_frame_word_read (output.raw) == http2.HTTP2_STREAM_ID_MAX

	def test_setting (self):
		output = ctypes.create_string_buffer (http2.HTTP2_FRAME_SETTING_SIZE * 2)
		http2.http2_frame_setting_write (output, http2.HTTP2_SETTING_ENABLE_PUSH, 0)
		http2.http2_frame_setting_write (
			ctypes.byref (output, http2.HTTP2_FRAME_SETTING_SIZE), http2.HTTP2_SETTING_MAX_FRAME_SIZE, SETTING_VALUE
		)

		setting = ctypes.c_uint16 ()
		value = ctypes.c_uint32 ()
		http2.http2_frame_setting_read (output.raw, 1, ctypes.byref (setting), ctypes.byref (value))
		assert (setting.value, value.value) == (http2.HTTP2_SETTING_MAX_FRAME_SIZE, SETTING_VALUE)

	def test_names (self):
		assert http2.http2_frame_type_to_string (http2.HTTP2_FRAME_TYPE_WINDOW_UPDATE) == b"WINDOW_UPDATE"
		assert http2.http2_frame_type_to_string (FRAME_UNKNOWN_TYPE) == b"Unknown"
		assert http2.http2_frame_type_is_known (http2.HTTP2_FRAME_TYPE_PRIORITY_UPDATE)
		assert not http2.http2_frame_type_is_known (FRAME_UNKNOWN_TYPE)
		assert http2.http2_error_to_string (http2.HTTP2_ERROR_ENHANCE_YOUR_CALM) == b"ENHANCE_YOUR_CALM"
		assert http2.http2_error_description (http2.HTTP2_ERROR_NO_ERROR) == b"The condition is not an error"
		assert http2.http2_error_to_string (OUT_OF_TABLE) == b"Unknown"
		assert http2.http2_setting_to_string (http2.HTTP2_SETTING_MAX_FRAME_SIZE) == b"SETTINGS_MAX_FRAME_SIZE"
		assert http2.http2_setting_to_string (OUT_OF_TABLE) == b"Unknown"

	def test_preface (self):
		assert len (http2.HTTP2_CLIENT_PREFACE) == http2.HTTP2_CLIENT_PREFACE_SIZE

class TestStreams:

	@pytest.mark.parametrize ("state, event, error, after", [
		(http2.HTTP2_STREAM_STATE_IDLE, http2.HTTP2_STREAM_EVENT_RECEIVE_HEADERS, http2.HTTP2_ERROR_NO_ERROR, http2.HTTP2_STREAM_STATE_OPEN),
		(http2.HTTP2_STREAM_STATE_IDLE, http2.HTTP2_STREAM_EVENT_RECEIVE_HEADERS_END, http2.HTTP2_ERROR_NO_ERROR, http2.HTTP2_STREAM_STATE_HALF_CLOSED_REMOTE),
		(http2.HTTP2_STREAM_STATE_IDLE, http2.HTTP2_STREAM_EVENT_RECEIVE_DATA, http2.HTTP2_ERROR_PROTOCOL_ERROR, http2.HTTP2_STREAM_STATE_IDLE),
		(http2.HTTP2_STREAM_STATE_IDLE, http2.HTTP2_STREAM_EVENT_SEND_DATA, http2.HTTP2_ERROR_INTERNAL_ERROR, http2.HTTP2_STREAM_STATE_IDLE),
		(http2.HTTP2_STREAM_STATE_OPEN, http2.HTTP2_STREAM_EVENT_RECEIVE_DATA_END, http2.HTTP2_ERROR_NO_ERROR, http2.HTTP2_STREAM_STATE_HALF_CLOSED_REMOTE),
		(http2.HTTP2_STREAM_STATE_HALF_CLOSED_REMOTE, http2.HTTP2_STREAM_EVENT_RECEIVE_DATA, http2.HTTP2_ERROR_STREAM_CLOSED, http2.HTTP2_STREAM_STATE_HALF_CLOSED_REMOTE),
		(http2.HTTP2_STREAM_STATE_HALF_CLOSED_REMOTE, http2.HTTP2_STREAM_EVENT_SEND_DATA_END, http2.HTTP2_ERROR_NO_ERROR, http2.HTTP2_STREAM_STATE_CLOSED),
		(http2.HTTP2_STREAM_STATE_HALF_CLOSED_LOCAL, http2.HTTP2_STREAM_EVENT_SEND_DATA, http2.HTTP2_ERROR_INTERNAL_ERROR, http2.HTTP2_STREAM_STATE_HALF_CLOSED_LOCAL),
		(http2.HTTP2_STREAM_STATE_CLOSED, http2.HTTP2_STREAM_EVENT_RECEIVE_RESET, http2.HTTP2_ERROR_NO_ERROR, http2.HTTP2_STREAM_STATE_CLOSED),
		(http2.HTTP2_STREAM_STATE_CLOSED, http2.HTTP2_STREAM_EVENT_RECEIVE_HEADERS, http2.HTTP2_ERROR_STREAM_CLOSED, http2.HTTP2_STREAM_STATE_CLOSED)
	])
	def test_state_next (self, state, event, error, after):
		assert http2.http2_stream_next (state, event) == (error, after)

	def test_an_event_out_of_the_table (self):
		assert http2.http2_stream_next (http2.HTTP2_STREAM_STATE_OPEN, OUT_OF_TABLE) == (
			http2.HTTP2_ERROR_INTERNAL_ERROR, http2.HTTP2_STREAM_STATE_OPEN
		)

	def test_window_increase (self):
		window = ctypes.c_int64 (http2.HTTP2_WINDOW_DEFAULT_SIZE)

		assert http2.http2_window_increase (ctypes.byref (window), 1) == http2.HTTP2_ERROR_NO_ERROR
		assert window.value == http2.HTTP2_WINDOW_DEFAULT_SIZE + 1
		assert http2.http2_window_increase (ctypes.byref (window), 0) == http2.HTTP2_ERROR_PROTOCOL_ERROR
		assert http2.http2_window_increase (ctypes.byref (window), http2.HTTP2_WINDOW_MAX_SIZE) == http2.HTTP2_ERROR_FLOW_CONTROL_ERROR
		assert window.value == http2.HTTP2_WINDOW_DEFAULT_SIZE + 1

	def test_window_consume (self):
		window = ctypes.c_int64 (len (POST_BODY))

		assert http2.http2_window_consume (ctypes.byref (window), len (POST_BODY) + 1) == http2.HTTP2_ERROR_FLOW_CONTROL_ERROR
		assert http2.http2_window_consume (ctypes.byref (window), len (POST_BODY)) == http2.HTTP2_ERROR_NO_ERROR
		assert window.value == 0

		# an empty frame takes nothing, also from a window without space
		assert http2.http2_window_consume (ctypes.byref (window), 0) == http2.HTTP2_ERROR_NO_ERROR

	def test_window_adjust_can_be_negative (self):
		window = ctypes.c_int64 (0)

		assert http2.http2_window_adjust (ctypes.byref (window), http2.HTTP2_WINDOW_DEFAULT_SIZE, 0) == http2.HTTP2_ERROR_NO_ERROR
		assert window.value == -http2.HTTP2_WINDOW_DEFAULT_SIZE

	def test_names (self):
		assert http2.http2_stream_state_to_string (http2.HTTP2_STREAM_STATE_HALF_CLOSED_LOCAL) == b"Half Closed Local"
		assert http2.http2_stream_event_to_string (http2.HTTP2_STREAM_EVENT_RECEIVE_DATA_END) == b"Receive Data End Stream"
		assert http2.http2_stream_state_to_string (OUT_OF_TABLE) == b"Undefined"

class TestHuffman:

	def test_the_example_of_rfc_7541 (self):
		assert http2.http2_huffman_encoded_size (RFC_AUTHORITY, len (RFC_AUTHORITY)) == len (RFC_AUTHORITY_HUFFMAN)
		assert http2.huffman_encode (RFC_AUTHORITY) == RFC_AUTHORITY_HUFFMAN
		assert http2.huffman_decode (RFC_AUTHORITY_HUFFMAN) == RFC_AUTHORITY

	def test_an_empty_string (self):
		assert http2.huffman_encode (b"") == b""
		assert http2.huffman_decode (b"") == b""

	def test_a_small_output_is_left_untouched (self):
		output = ctypes.create_string_buffer (len (RFC_AUTHORITY_HUFFMAN) - 1)
		assert http2.http2_huffman_encode (RFC_AUTHORITY, len (RFC_AUTHORITY), output, len (output)) == 0

	def test_a_padding_of_zeros (self):
		assert http2.huffman_encode (SYMBOL) == SYMBOL_HUFFMAN

		decoded = ctypes.c_size_t ()
		error = http2.http2_huffman_decode (SYMBOL_ZERO_PADDING, len (SYMBOL_ZERO_PADDING), None, 0, ctypes.byref (decoded))
		assert error == http2.HTTP2_HUFFMAN_ERROR_PADDING
		assert http2.huffman_decode (SYMBOL_ZERO_PADDING) is None

	def test_symbols (self):
		assert http2.http2_huffman_symbol_bits (ord ("a")) == http2.HTTP2_HUFFMAN_CODE_MIN_BITS
		assert http2.http2_huffman_symbol_bits (http2.HTTP2_HUFFMAN_END_OF_STRING) == http2.HTTP2_HUFFMAN_CODE_MAX_BITS
		assert http2.http2_huffman_symbol_bits (http2.HTTP2_HUFFMAN_SYMBOLS) == 0
		assert http2.http2_huffman_symbol_code (http2.HTTP2_HUFFMAN_SYMBOLS) == 0

	def test_names (self):
		assert http2.http2_huffman_error_to_string (http2.HTTP2_HUFFMAN_ERROR_PADDING_SIZE) == b"Padding Size"
		assert http2.http2_huffman_error_description (http2.HTTP2_HUFFMAN_ERROR_NONE) == b"No error"
		assert http2.http2_huffman_error_to_string (OUT_OF_TABLE) == b"Undefined"

class TestHuffmanProperties:

	pytestmark = [pytest.mark.fuzz]

	@given (value=strategies.binary ())
	def test_round_trip (self, value):
		encoded = http2.huffman_encode (value)

		assert len (encoded) == http2.http2_huffman_encoded_size (value, len (value))
		assert http2.huffman_decode (encoded) == value

	@given (value=strategies.binary ())
	def test_any_bytes_decode_or_fail (self, value):
		decoded = http2.huffman_decode (value)
		assert (decoded is None) or (http2.huffman_encode (decoded) == value)

@pytest.fixture
def encoder ():
	encoder = http2.http2_hpack_encoder_create (TABLE_SIZE)

	yield encoder

	http2.http2_hpack_encoder_delete (encoder)

@pytest.fixture
def decoder ():
	decoder = http2.http2_hpack_decoder_create (TABLE_SIZE)

	yield decoder

	http2.http2_hpack_decoder_delete (decoder)

class TestHpack:

	@pytest.mark.parametrize ("value, prefix_bits, encoded", [
		(INTEGER_SMALL, INTEGER_PREFIX_BITS, INTEGER_SMALL_BYTES),
		(INTEGER_LARGE, INTEGER_PREFIX_BITS, INTEGER_LARGE_BYTES),
		(INTEGER_FULL, INTEGER_FULL_PREFIX_BITS, INTEGER_FULL_BYTES)
	])
	def test_integers_of_rfc_7541 (self, value, prefix_bits, encoded):
		output = ctypes.create_string_buffer (http2.HTTP2_HPACK_INTEGER_MAX_SIZE)
		written = http2.http2_hpack_integer_encode (value, prefix_bits, 0, output)
		assert output.raw[:written] == encoded

		read_value = ctypes.c_uint32 ()
		read = ctypes.c_size_t ()
		error = http2.http2_hpack_integer_decode (encoded, len (encoded), prefix_bits, ctypes.byref (read_value), ctypes.byref (read))
		assert (error, read_value.value, read.value) == (http2.HTTP2_HPACK_ERROR_NONE, value, len (encoded))

	def test_a_truncated_integer (self):
		read_value = ctypes.c_uint32 ()
		read = ctypes.c_size_t ()

		error = http2.http2_hpack_integer_decode (
			INTEGER_LARGE_BYTES[:-1], len (INTEGER_LARGE_BYTES) - 1, INTEGER_PREFIX_BITS,
			ctypes.byref (read_value), ctypes.byref (read)
		)
		assert error == http2.HTTP2_HPACK_ERROR_TRUNCATED

	def test_static_table (self):
		length = ctypes.c_size_t ()

		assert http2.http2_hpack_static_name (STATIC_METHOD_GET, ctypes.byref (length)) == b":method"
		assert length.value == len (b":method")
		assert http2.http2_hpack_static_value (STATIC_METHOD_GET, None) == b"GET"
		assert http2.http2_hpack_static_name (http2.HTTP2_HPACK_STATIC_ENTRIES + 1, None) is None
		assert http2.http2_hpack_static_name (0, None) is None

	def test_field_size (self):
		assert http2.http2_hpack_field_size (len (b":path"), len (b"/")) == len (b":path/") + http2.HTTP2_HPACK_ENTRY_OVERHEAD

	def test_encode_and_decode (self, encoder, decoder):
		block = http2.hpack_encode (encoder, REQUEST_FIELDS)
		assert block

		error, fields = http2.hpack_decode (decoder, block)
		assert error == http2.HTTP2_HPACK_ERROR_NONE
		assert [field[:2] for field in fields] == [field[:2] for field in REQUEST_FIELDS]

		# the sensitive field is never indexed, the others that are not in the static table are
		assert fields[-1][2]
		assert http2.http2_hpack_decoder_table_entries (decoder) == http2.http2_hpack_encoder_table_entries (encoder)
		assert http2.http2_hpack_decoder_table_size (decoder) == http2.http2_hpack_encoder_table_size (encoder)

	def test_the_second_block_uses_the_dynamic_table (self, encoder, decoder):
		first = http2.hpack_encode (encoder, REQUEST_FIELDS)
		second = http2.hpack_encode (encoder, REQUEST_FIELDS)
		assert len (second) < len (first)

		assert http2.hpack_decode (decoder, first)[0] == http2.HTTP2_HPACK_ERROR_NONE
		error, fields = http2.hpack_decode (decoder, second)
		assert (error, len (fields)) == (http2.HTTP2_HPACK_ERROR_NONE, len (REQUEST_FIELDS))

	def test_a_list_over_its_limit_keeps_the_table (self, encoder, decoder):
		block = http2.hpack_encode (encoder, REQUEST_FIELDS)
		limit = http2.http2_hpack_field_size (len (b":method"), len (b"GET"))

		error, fields = http2.hpack_decode (decoder, block, limit)
		assert error == http2.HTTP2_HPACK_ERROR_LIST_SIZE
		assert http2.http2_hpack_error_keeps_table (error)
		assert len (fields) < len (REQUEST_FIELDS)

	def test_a_truncated_block (self, encoder, decoder):
		block = http2.hpack_encode (encoder, REQUEST_FIELDS)

		error, _ = http2.hpack_decode (decoder, block[:-1])
		assert error != http2.HTTP2_HPACK_ERROR_NONE
		assert not http2.http2_hpack_error_keeps_table (error)

	def test_a_limit_above_the_creation_is_rejected (self, decoder):
		assert http2.http2_hpack_decoder_set_max_table_size (decoder, http2.HTTP2_HPACK_MAX_TABLE_SIZE + 1) == 1
		assert http2.http2_hpack_decoder_set_max_table_size (decoder, TABLE_SIZE) == 0

	def test_null_coders (self):
		assert http2.http2_hpack_decoder_table_size (None) == 0
		assert http2.http2_hpack_encoder_table_entries (None) == 0
		http2.http2_hpack_decoder_delete (None)
		http2.http2_hpack_encoder_delete (None)

	def test_names (self):
		assert http2.http2_hpack_error_to_string (http2.HTTP2_HPACK_ERROR_UPDATE_MISSING) == b"Update Missing"
		assert http2.http2_hpack_error_description (http2.HTTP2_HPACK_ERROR_NONE) == b"No error"
		assert http2.http2_hpack_error_to_string (OUT_OF_TABLE) == b"Undefined"

class TestRequestFields:

	def _check (self, fields_list: list) -> tuple:
		fields = http2.Http2RequestFields ()
		http2.http2_request_fields_init (fields)

		errors = []
		for field in fields_list:
			kind = ctypes.c_int ()
			errors.append (http2.http2_request_fields_check (fields, http2.http2_hpack_field (*field), ctypes.byref (kind)))

		return (errors, fields)

	def test_a_valid_request (self):
		errors, fields = self._check (REQUEST_FIELDS)

		assert set (errors) == {http2.HTTP2_FIELDS_ERROR_NONE}
		assert http2.http2_request_fields_end (fields, False) == http2.HTTP2_FIELDS_ERROR_NONE
		assert fields.count == len (REQUEST_FIELDS)
		assert fields.found[http2.HTTP2_FIELD_KIND_PATH] and fields.regular

	@pytest.mark.parametrize ("field, error", [
		((b"User-Agent", b"x"), http2.HTTP2_FIELDS_ERROR_NAME),
		((b"x-value", b"a\r\nb"), http2.HTTP2_FIELDS_ERROR_VALUE),
		((b":status", b"200"), http2.HTTP2_FIELDS_ERROR_PSEUDO_UNKNOWN),
		((b":path", b"/again"), http2.HTTP2_FIELDS_ERROR_PSEUDO_REPEATED),
		((b"connection", b"close"), http2.HTTP2_FIELDS_ERROR_CONNECTION),
		((b"te", b"gzip"), http2.HTTP2_FIELDS_ERROR_TE),
		((b"content-length", b"five"), http2.HTTP2_FIELDS_ERROR_CONTENT_LENGTH)
	])
	def test_a_malformed_field (self, field, error):
		errors, _ = self._check (REQUEST_FIELDS[:3] + [field])
		assert errors[-1] == error

	def test_a_pseudo_header_after_a_regular_field (self):
		errors, _ = self._check ([REQUEST_FIELDS[0], (b"accept", b"*/*"), REQUEST_FIELDS[2]])
		assert errors[-1] == http2.HTTP2_FIELDS_ERROR_PSEUDO_LATE

	def test_a_request_without_its_path (self):
		errors, fields = self._check (REQUEST_FIELDS[:2])

		assert set (errors) == {http2.HTTP2_FIELDS_ERROR_NONE}
		assert http2.http2_request_fields_end (fields, False) == http2.HTTP2_FIELDS_ERROR_PSEUDO_MISSING

	def test_trailers (self):
		assert http2.http2_trailer_field_check (http2.http2_hpack_field (b"x-checksum", b"abc")) == http2.HTTP2_FIELDS_ERROR_NONE
		assert http2.http2_trailer_field_check (http2.http2_hpack_field (b":path", b"/")) != http2.HTTP2_FIELDS_ERROR_NONE

	def test_names (self):
		assert http2.http2_fields_error_to_string (http2.HTTP2_FIELDS_ERROR_PSEUDO_MISSING) == b"Pseudo Missing"
		assert http2.http2_fields_error_description (http2.HTTP2_FIELDS_ERROR_NONE) == b"No error"
		assert http2.http2_fields_error_to_string (OUT_OF_TABLE) == b"Undefined"

@pytest.fixture
def writer ():
	writer = http2.http2_request_writer_create (0)

	yield writer

	http2.http2_request_writer_delete (writer)

class TestBridge:

	def _fields (self, writer, fields: list) -> list:
		return [http2.http2_request_writer_field (writer, http2.http2_hpack_field (*field)) for field in fields]

	def test_a_get_is_a_request_of_http_1_1 (self, writer):
		assert set (self._fields (writer, REQUEST_FIELDS)) == {http2.HTTP2_BRIDGE_ERROR_NONE}
		assert http2.http2_request_writer_text (writer) is None

		assert http2.http2_request_writer_head_end (writer, True) == http2.HTTP2_BRIDGE_ERROR_NONE
		assert http2.http2_request_writer_end (writer) == http2.HTTP2_BRIDGE_ERROR_NONE

		request = http2.http2_request_writer_text (writer)
		assert request.startswith (b"GET /api/h2?a=1 HTTP/1.1\r\n")
		assert b"Host: localhost\r\n" in request
		assert b"user-agent: pycerver\r\n" in request
		assert request.endswith (b"\r\n\r\n")
		assert not http2.http2_request_writer_is_head (writer)

	def test_a_post_with_its_length (self, writer):
		fields = [(b":method", b"POST")] + REQUEST_FIELDS[1:4] + [(b"content-length", str (len (POST_BODY)).encode ())]
		assert set (self._fields (writer, fields)) == {http2.HTTP2_BRIDGE_ERROR_NONE}

		assert http2.http2_request_writer_head_end (writer, False) == http2.HTTP2_BRIDGE_ERROR_NONE
		assert http2.http2_request_writer_data (writer, POST_BODY, len (POST_BODY)) == http2.HTTP2_BRIDGE_ERROR_NONE
		assert http2.http2_request_writer_end (writer) == http2.HTTP2_BRIDGE_ERROR_NONE

		request = http2.http2_request_writer_text (writer)
		assert request.startswith (b"POST /api/h2?a=1 HTTP/1.1\r\n")
		assert request.endswith (b"\r\n\r\n" + POST_BODY)

	def test_more_data_than_its_length (self, writer):
		fields = [(b":method", b"POST")] + REQUEST_FIELDS[1:4] + [(b"content-length", b"1")]
		self._fields (writer, fields)

		assert http2.http2_request_writer_head_end (writer, False) == http2.HTTP2_BRIDGE_ERROR_NONE
		assert http2.http2_request_writer_data (writer, POST_BODY, len (POST_BODY)) == http2.HTTP2_BRIDGE_ERROR_LENGTH

	def test_a_malformed_field (self, writer):
		assert self._fields (writer, [(b"Bad-Name", b"x")]) == [http2.HTTP2_BRIDGE_ERROR_FIELDS]
		assert http2.http2_request_writer_fields_error (writer) == http2.HTTP2_FIELDS_ERROR_NAME

	def test_a_head_without_its_path (self, writer):
		self._fields (writer, REQUEST_FIELDS[:2])

		assert http2.http2_request_writer_head_end (writer, True) == http2.HTTP2_BRIDGE_ERROR_FIELDS
		assert http2.http2_request_writer_fields_error (writer) == http2.HTTP2_FIELDS_ERROR_PSEUDO_MISSING

	def test_connect_is_not_served (self, writer):
		self._fields (writer, [(b":method", b"CONNECT"), (b":authority", b"localhost:443")])
		assert http2.http2_request_writer_head_end (writer, True) == http2.HTTP2_BRIDGE_ERROR_CONNECT

	# cerver 2.1b-28: the extended CONNECT of a WebSocket (RFC 8441) is the GET of its upgrade
	def test_the_connect_of_a_websocket_is_a_tunnel (self, writer):
		fields = [
			(b":method", b"CONNECT"), (b":protocol", b"websocket"), (b":scheme", b"http"),
			(b":path", b"/ws/echo"), (b":authority", b"localhost"), (b"sec-websocket-version", b"13")
		]
		assert set (self._fields (writer, fields)) == {http2.HTTP2_BRIDGE_ERROR_NONE}
		assert http2.http2_request_writer_head_end (writer, False) == http2.HTTP2_BRIDGE_ERROR_NONE
		assert http2.http2_request_writer_is_tunnel (writer)

		request = http2.http2_request_writer_text (writer)
		assert request.startswith (b"GET /ws/echo HTTP/1.1\r\n")
		assert b"upgrade: websocket\r\n" in request.lower ()
		assert b"sec-websocket-key: " in request.lower ()

	def test_a_get_is_not_a_tunnel (self, writer):
		self._fields (writer, REQUEST_FIELDS)

		assert http2.http2_request_writer_head_end (writer, True) == http2.HTTP2_BRIDGE_ERROR_NONE
		assert not http2.http2_request_writer_is_tunnel (writer)

	def test_data_before_the_head (self, writer):
		assert http2.http2_request_writer_data (writer, POST_BODY, len (POST_BODY)) == http2.HTTP2_BRIDGE_ERROR_STATE

	def test_a_head_request (self, writer):
		self._fields (writer, [(b":method", b"HEAD")] + REQUEST_FIELDS[1:4])

		assert http2.http2_request_writer_head_end (writer, True) == http2.HTTP2_BRIDGE_ERROR_NONE
		assert http2.http2_request_writer_is_head (writer)

	def test_names (self):
		assert http2.http2_bridge_error_to_string (http2.HTTP2_BRIDGE_ERROR_CONNECT) == b"Connect"
		assert http2.http2_bridge_error_description (http2.HTTP2_BRIDGE_ERROR_NONE) == b"No error"
		assert http2.http2_bridge_error_to_string (OUT_OF_TABLE) == b"Undefined"
