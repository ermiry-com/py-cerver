"""Unit tests for cerver.settings: every kind and its limits, the files of secrets, every
error at once, that a secret never leaves, and that the module needs nothing of cerver."""

import ast
import copy
import gc
import json
import os
import pickle
import pytest
import subprocess
import sys
import time
from pathlib import Path

from cerver.settings import SETTING_SECRET_TEXT
from cerver.settings import Secret
from cerver.settings import Settings
from cerver.settings import SettingsError
from cerver.settings import setting_bool
from cerver.settings import setting_choice
from cerver.settings import setting_float
from cerver.settings import setting_int
from cerver.settings import setting_list
from cerver.settings import setting_secret
from cerver.settings import setting_str

pytestmark = [pytest.mark.unit]

MODULE_PATH = Path (__file__).resolve ().parents[2] / "cerver" / "settings.py"

SECRET = "hunter2-Zq9"

LOAD_WITHOUT_CERVER = """
import importlib.util
import sys
import time

spec = importlib.util.spec_from_file_location ("settings", sys.argv[1])
settings = importlib.util.module_from_spec (spec)
spec.loader.exec_module (settings)

class Config (settings.Settings):
	PORT = settings.setting_int (default=5000)
	KEY = settings.setting_secret ()

config = Config.load ({ "PORT": "8080", "KEY": "value" })

assert "cerver" not in sys.modules
assert "ctypes" not in sys.modules

print (config.PORT, config.KEY)
"""

class Config (Settings):
	PORT = setting_int (default=5000, minimum=1, maximum=65535)
	DEBUG = setting_bool (default=False)
	MONGO_URI = setting_secret ()

def one (setting, environ: dict):
	"""The value of one setting named VALUE in an environment."""
	class One (Settings):
		VALUE = setting

	return One.load (environ).VALUE

def problem (setting, environ: dict) -> str:
	"""The reason why one setting named VALUE is wrong."""
	with pytest.raises (SettingsError) as raised:
		one (setting, environ)

	assert len (raised.value.problems) == 1
	assert raised.value.problems[0][0] == "VALUE"

	return raised.value.problems[0][1]

def frames_texts (error: BaseException) -> list:
	"""The repr of every local of the frames of the module in the traceback of an error; the ones of the caller have its environment."""
	texts = list ()

	traceback = error.__traceback__
	while (traceback is not None):
		if (traceback.tb_frame.f_code.co_filename == str (MODULE_PATH)):
			texts.extend (repr (value) for value in traceback.tb_frame.f_locals.values ())

		traceback = traceback.tb_next

	return texts

class TestLoad:

	def test_the_example_of_the_design (self):
		config = Config.load ({ "MONGO_URI": SECRET })

		assert (config.PORT, config.DEBUG, config.MONGO_URI.reveal ()) == (5000, False, SECRET)

	def test_it_reads_the_environment_of_the_process (self, monkeypatch):
		monkeypatch.setenv ("PORT", "8080")
		monkeypatch.setenv ("MONGO_URI", SECRET)
		monkeypatch.delenv ("DEBUG", raising=False)

		assert Config.load ().PORT == 8080

	def test_every_error_comes_at_once_in_the_order_of_the_class (self):
		with pytest.raises (SettingsError) as raised:
			Config.load ({ "PORT": "70000", "DEBUG": "maybe" })

		assert raised.value.problems == (("PORT", "is above 65535"), ("DEBUG", "is not a valid bool"), ("MONGO_URI", "is missing"))
		assert str (raised.value) == "PORT is above 65535; DEBUG is not a valid bool; MONGO_URI is missing"

	def test_a_subclass_has_the_settings_of_its_bases (self):
		class Base (Settings):
			NAME = setting_str ()
			PORT = setting_int (default=1)

		class Service (Base):
			PORT = setting_int (default=2)
			WORKERS = setting_int (default=4)

		config = Service.load ({ "NAME": "items" })

		assert (config.NAME, config.PORT, config.WORKERS) == ("items", 2, 4)
		assert [setting["name"] for setting in Service.describe ()] == ["NAME", "PORT", "WORKERS"]
		assert [setting["name"] for setting in Base.describe ()] == ["NAME", "PORT"]

	def test_what_was_loaded_can_not_be_changed (self):
		config = Config.load ({ "MONGO_URI": SECRET })

		with pytest.raises (AttributeError):
			config.PORT = 1

		with pytest.raises (AttributeError):
			del config.PORT

		assert config.PORT == 5000

	def test_a_variable_that_is_not_declared_is_ignored (self):
		assert Config.load ({ "MONGO_URI": SECRET, "OTHER": "x" }).PORT == 5000

	def test_describe (self):
		assert Config.describe () == [
			{ "name": "PORT", "kind": "int", "required": False, "default": 5000 },
			{ "name": "DEBUG", "kind": "bool", "required": False, "default": False },
			{ "name": "MONGO_URI", "kind": "secret", "required": True, "default": None }
		]

class TestKinds:

	@pytest.mark.parametrize ("text, value", [("abc", "abc"), (" a b ", " a b "), ("ñandú", "ñandú")])
	def test_a_text_is_what_was_set (self, text: str, value: str):
		assert one (setting_str (), { "VALUE": text }) == value

	def test_a_text_that_is_missing_is_an_error_and_not_none (self):
		assert problem (setting_str (), dict ()) == "is missing"

	@pytest.mark.parametrize ("value", [5, 1.5, True, b"abc", ["abc"]])
	def test_what_is_not_a_text_is_an_error (self, value):
		assert problem (setting_str (), { "VALUE": value }) == "is not a valid str"
		assert problem (setting_str (max_len=3), { "VALUE": value }) == "is not a valid str"
		assert problem (setting_int (), { "VALUE": value }) == "is not a valid int"

	def test_an_empty_text (self):
		assert problem (setting_str (), { "VALUE": "" }) == "is empty"
		assert one (setting_str (empty=True), { "VALUE": "" }) == ""

	def test_a_text_with_a_default_of_none_is_optional (self):
		assert one (setting_str (default=None), dict ()) is None

	def test_a_text_that_is_too_long (self):
		assert one (setting_str (max_len=3), { "VALUE": "abc" }) == "abc"
		assert problem (setting_str (max_len=3), { "VALUE": "abcd" }) == "is longer than 3"

	@pytest.mark.parametrize ("text, value", [("0", 0), ("42", 42), ("-7", -7), ("+7", 7), (" 8 ", 8), ("007", 7), (str (2 ** 70), 2 ** 70)])
	def test_an_integer (self, text: str, value: int):
		assert one (setting_int (), { "VALUE": text }) == value

	@pytest.mark.parametrize ("text", ["", " ", "abc", "1.0", "1e3", "1_000", "0x10", "٣", "1 2", "--1", "true"])
	def test_what_is_not_an_integer (self, text: str):
		assert problem (setting_int (), { "VALUE": text }) == "is not a valid int"

	def test_the_limits_of_an_integer (self):
		setting = setting_int (minimum=1, maximum=10)

		assert (one (setting, { "VALUE": "1" }), one (setting, { "VALUE": "10" })) == (1, 10)
		assert problem (setting, { "VALUE": "0" }) == "is below 1"
		assert problem (setting, { "VALUE": "11" }) == "is above 10"

	@pytest.mark.parametrize ("text, value", [("0", 0.0), ("1.5", 1.5), ("-2.25", -2.25), ("1e3", 1000.0), (" 3 ", 3.0)])
	def test_a_number (self, text: str, value: float):
		assert one (setting_float (), { "VALUE": text }) == value

	@pytest.mark.parametrize ("text", ["", "abc", "nan", "NaN", "inf", "-inf", "Infinity", "1e999", "1,5"])
	def test_what_is_not_a_finite_number (self, text: str):
		assert problem (setting_float (), { "VALUE": text }) == "is not a valid float"

	def test_the_limits_of_a_number (self):
		setting = setting_float (minimum=0, maximum=1)

		assert problem (setting, { "VALUE": "-0.1" }) == "is below 0"
		assert problem (setting, { "VALUE": "1.1" }) == "is above 1"

	@pytest.mark.parametrize ("text", ["true", "1", "yes", "TRUE", "Yes", " true "])
	def test_what_is_true (self, text: str):
		assert one (setting_bool (), { "VALUE": text }) is True

	@pytest.mark.parametrize ("text", ["false", "0", "no", "FALSE", "No", " 0 "])
	def test_what_is_false (self, text: str):
		assert one (setting_bool (default=True), { "VALUE": text }) is False

	@pytest.mark.parametrize ("text", ["", "on", "off", "y", "n", "2", "t", "si", "truee"])
	def test_what_is_not_a_boolean (self, text: str):
		assert problem (setting_bool (default=False), { "VALUE": text }) == "is not a valid bool"

	def test_a_choice (self):
		setting = setting_choice (["development", "test", "production"], default="development")

		assert one (setting, dict ()) == "development"
		assert one (setting, { "VALUE": " test " }) == "test"
		assert problem (setting, { "VALUE": "Test" }) == "is not one of development, test, production"

	def test_a_list (self):
		assert one (setting_list (), { "VALUE": "a, b,c" }) == ["a", "b", "c"]
		assert one (setting_list (), { "VALUE": "" }) == []
		assert one (setting_list (), { "VALUE": "  " }) == []
		assert one (setting_list (separator=";"), { "VALUE": "a,b;c" }) == ["a,b", "c"]

	def test_a_list_of_another_kind (self):
		setting = setting_list (setting_int (minimum=1))

		assert one (setting, { "VALUE": "1, 2,3" }) == [1, 2, 3]
		assert problem (setting, { "VALUE": "1,x" }) == "is not a valid int"
		assert problem (setting, { "VALUE": "1,0" }) == "is below 1"

	def test_a_list_with_an_empty_item (self):
		assert problem (setting_list (), { "VALUE": "a,,b" }) == "is empty"

	def test_the_limits_of_a_list (self):
		setting = setting_list (min_items=1, max_items=2)

		assert problem (setting, { "VALUE": "" }) == "has less than 1 items"
		assert problem (setting, { "VALUE": "a,b,c" }) == "has more than 2 items"

	def test_the_default_of_a_list_is_a_new_one_each_time (self):
		class Lists (Settings):
			GIVEN = setting_list (default=["a"])
			MADE = setting_list (default=list)

		first = Lists.load (dict ())
		first.GIVEN.append ("b")
		first.MADE.append ("b")

		second = Lists.load (dict ())

		assert (second.GIVEN, second.MADE) == (["a"], [])
		assert Lists.describe ()[0]["default"] == ["a"]

	def test_a_list_of_secrets_is_rejected_when_it_is_declared (self):
		with pytest.raises (TypeError):
			setting_list (setting_secret ())

class TestFiles:

	def write (self, tmp_path, content: bytes) -> str:
		path = tmp_path / "value"
		path.write_bytes (content)

		return str (path)

	@pytest.mark.parametrize ("content, value", [
		(b"abc", "abc"), (b"abc\n", "abc"), (b"abc\n\n", "abc\n"), (b"abc\r\n", "abc"), (b" abc \n", " abc "), (b"a\nb\n", "a\nb")
	])
	def test_only_one_new_line_is_removed (self, tmp_path, content: bytes, value: str):
		assert one (setting_secret (), { "VALUE_FILE": self.write (tmp_path, content) }).reveal () == value

	def test_any_kind_reads_its_file (self, tmp_path):
		assert one (setting_int (), { "VALUE_FILE": self.write (tmp_path, b"8080\n") }) == 8080

	def test_the_two_at_once_are_an_error (self, tmp_path):
		assert problem (setting_secret (), { "VALUE": SECRET, "VALUE_FILE": self.write (tmp_path, b"x") }) == "and VALUE_FILE are both set"

	@pytest.mark.parametrize ("content", [b"", b"\n", b"\r\n"])
	def test_an_empty_file (self, tmp_path, content: bytes):
		assert problem (setting_secret (), { "VALUE_FILE": self.write (tmp_path, content) }) == "has an empty file"

	def test_a_file_that_is_not_there (self, tmp_path):
		assert problem (setting_secret (), { "VALUE_FILE": str (tmp_path / "none") }) == "has a file that can not be read"

	def test_a_directory (self, tmp_path):
		assert problem (setting_secret (), { "VALUE_FILE": str (tmp_path) }) == "has a file that can not be read"

	def test_a_file_that_is_not_text (self, tmp_path):
		assert problem (setting_secret (), { "VALUE_FILE": self.write (tmp_path, b"\xff\xfe\x00") }) == "has a file that can not be read"

	def test_the_error_of_a_file_has_neither_its_path_nor_its_content (self, tmp_path):
		path = self.write (tmp_path, f"{SECRET}\n".encode ())

		with pytest.raises (SettingsError) as raised:
			one (setting_int (), { "VALUE_FILE": path })

		assert (SECRET not in str (raised.value)) and (path not in str (raised.value))

class TestSecrets:

	def test_it_is_never_printed (self):
		secret = Secret (SECRET)

		texts = [repr (secret), str (secret), f"{secret}", f"{secret!r}", f"{secret:>20}", "%s" % secret, "%r" % (secret,), "{}".format (secret), repr ([secret]), repr ({ "key": secret })]

		assert all (SECRET not in text for text in texts)
		assert texts[0] == SETTING_SECRET_TEXT

	def test_it_is_revealed_only_when_asked (self):
		assert Secret (SECRET).reveal () == SECRET

	def test_it_has_no_attribute_with_its_value_by_its_name (self):
		secret = Secret (SECRET)

		assert not hasattr (secret, "__dict__")
		assert not hasattr (secret, "value")

	def test_it_can_not_be_serialized (self):
		secret = Secret (SECRET)

		for serialize in (json.dumps, pickle.dumps, copy.copy, copy.deepcopy):
			with pytest.raises (TypeError) as raised:
				serialize (secret)

			assert SECRET not in str (raised.value)

		with pytest.raises (TypeError):
			json.dumps ({ "key": secret })

	def test_two_are_compared_by_their_values (self):
		assert Secret (SECRET) == Secret (SECRET)
		assert Secret (SECRET) != Secret ("other")
		assert Secret (SECRET) != SECRET

		with pytest.raises (TypeError):
			hash (Secret (SECRET))

	def test_it_takes_no_default (self):
		with pytest.raises (TypeError):
			setting_secret (default=SECRET)

	def test_one_that_is_not_required (self):
		assert one (setting_secret (required=False), dict ()) is None
		assert problem (setting_secret (), dict ()) == "is missing"
		assert problem (setting_secret (), { "VALUE": "" }) == "is empty"

	def test_the_settings_do_not_show_it (self):
		config = Config.load ({ "MONGO_URI": SECRET })

		assert repr (config) == "Config (PORT=5000, DEBUG=False, MONGO_URI=***)"
		assert SECRET not in str (config)
		assert SECRET not in repr (Config.describe ())
		assert SECRET not in repr (vars (config))

	def test_the_settings_with_one_can_not_be_serialized (self):
		config = Config.load ({ "MONGO_URI": SECRET })

		for serialize in (pickle.dumps, copy.deepcopy):
			with pytest.raises (TypeError):
				serialize (config)

	@pytest.mark.parametrize ("setting", [
		setting_int (), setting_int (minimum=1), setting_float (), setting_bool (), setting_choice (["a", "b"]), setting_list (setting_int ()),
		setting_str (max_len=3)
	])
	def test_a_wrong_value_is_nowhere_in_its_error (self, setting):
		"""A secret that was put in the variable of another kind by mistake."""
		with pytest.raises (SettingsError) as raised:
			one (setting, { "VALUE": SECRET })

		error = raised.value

		assert SECRET not in str (error)
		assert SECRET not in repr (error)
		assert SECRET not in repr (error.args)
		assert SECRET not in repr (error.problems)

		assert (error.__context__, error.__cause__) == (None, None)

		# what a tool that prints the locals of each frame would show
		texts = frames_texts (error)

		assert texts
		assert all (SECRET not in text for text in texts)

	def test_a_good_secret_is_not_in_the_error_of_another_variable (self):
		with pytest.raises (SettingsError) as raised:
			Config.load ({ "PORT": "x", "MONGO_URI": SECRET })

		assert raised.value.problems == (("PORT", "is not a valid int"),)
		assert all (SECRET not in text for text in frames_texts (raised.value))

class TestWithoutCerver:

	def test_it_imports_only_the_standard_library (self):
		tree = ast.parse (MODULE_PATH.read_text ())

		imported = list ()
		for node in ast.walk (tree):
			if (isinstance (node, ast.Import)):
				imported.extend (alias.name for alias in node.names)

			elif (isinstance (node, ast.ImportFrom)):
				assert node.level == 0, "a relative import loads the package, and libcerver with it"

				imported.append (node.module)

		assert imported
		assert all (name.split (".")[0] in sys.stdlib_module_names for name in imported)
		assert "ctypes" not in imported

	def test_it_loads_in_a_process_that_can_not_load_libcerver (self):
		environ = { **os.environ, "CERVER_LIBRARY": "/nonexistent/libcerver.so", "PYTHONPATH": "" }

		result = subprocess.run (
			[sys.executable, "-I", "-c", LOAD_WITHOUT_CERVER, str (MODULE_PATH)], capture_output=True, text=True, timeout=30, env=environ
		)

		assert (result.returncode, result.stdout.strip ()) == (0, "8080 ***"), result.stderr

class TestAudit:
	"""What the audit of the 25th of December found."""

	def test_the_settings_hide_a_secret_by_its_declaration (self):
		assert SECRET not in repr (Config ({ "PORT": 1, "DEBUG": False, "MONGO_URI": SECRET }))

	@pytest.mark.parametrize ("text", ["١٢٣", "1_0.5", "١.٥", "\u00a01.5", "0x1p3", "1.5f"])
	def test_a_number_has_only_ascii_digits (self, text: str):
		assert problem (setting_float (), { "VALUE": text }) == "is not a valid float"

	@pytest.mark.parametrize ("text", ["\u00a080", "80\u2003"])
	def test_only_ascii_spaces_are_removed (self, text: str):
		assert problem (setting_int (), { "VALUE": text }) == "is not a valid int"
		assert problem (setting_bool (), { "VALUE": text.replace ("80", "true") }) == "is not a valid bool"

	@pytest.mark.parametrize ("declare", [
		lambda: setting_bool (default="false"), lambda: setting_int (default=0, minimum=1), lambda: setting_int (default="5"), lambda: setting_int (default=True),
		lambda: setting_float (default=2, maximum=1), lambda: setting_float (default=float ("nan")), lambda: setting_choice (["a", "b"], default="c"),
		lambda: setting_str (default=5), lambda: setting_str (default="abcd", max_len=3), lambda: setting_list (default="a,b"), lambda: setting_list (separator="")
	])
	def test_a_default_that_its_setting_would_reject_is_an_error_when_it_is_declared (self, declare):
		with pytest.raises ((TypeError, ValueError)):
			declare ()

	def test_a_default_that_fails_is_one_more_problem (self):
		class Failing (Settings):
			FIRST = setting_list (default=lambda: 1 / 0)
			SECOND = setting_int ()

		with pytest.raises (SettingsError) as raised:
			Failing.load (dict ())

		assert raised.value.problems == (("FIRST", "has a default that failed"), ("SECOND", "is missing"))

	def test_a_setting_and_the_file_of_another_can_not_have_one_name (self):
		with pytest.raises (TypeError):
			class Collision (Settings):
				LOG = setting_str (default="x")
				LOG_FILE = setting_str (default="y")

	def test_a_setting_is_not_replaced_by_a_plain_value (self):
		with pytest.raises (TypeError):
			class Replaced (Config):
				PORT = 9

	def test_the_state_of_a_secret_is_not_given (self):
		with pytest.raises (TypeError):
			Secret (SECRET).__getstate__ ()

	@pytest.mark.parametrize ("content", [b" \n", b"\n\n", b"\t", b"\xef\xbb\xbf\n"])
	def test_a_secret_of_only_spaces_is_empty (self, tmp_path, content: bytes):
		path = tmp_path / "value"
		path.write_bytes (content)

		assert problem (setting_secret (), { "VALUE_FILE": str (path) }) in ("is empty", "has an empty file")

	def test_the_mark_of_a_file_is_not_part_of_its_value (self, tmp_path):
		path = tmp_path / "value"
		path.write_bytes (b"\xef\xbb\xbfabc\n")

		assert one (setting_secret (), { "VALUE_FILE": str (path) }).reveal () == "abc"

	def test_the_error_is_the_same_after_pickle (self):
		with pytest.raises (SettingsError) as raised:
			Config.load ({ "PORT": "x" })

		again = pickle.loads (pickle.dumps (raised.value))

		assert (again.problems, str (again)) == (raised.value.problems, str (raised.value))

	def test_the_problems_can_come_from_a_generator (self):
		error = SettingsError (problem for problem in [("A", "is missing")])

		assert (error.problems, str (error)) == ((("A", "is missing"),), "A is missing")

	def test_no_frame_keeps_a_wrong_value_after_its_error (self):
		gc.collect ()
		gc.disable ()

		try:
			for setting in (setting_choice (["a"]), setting_str (max_len=3), setting_int (maximum=1), setting_list (setting_int ())):
				with pytest.raises (SettingsError):
					one (setting, { "VALUE": f"7{SECRET}" if (setting.kind == "str") else "77" + SECRET * (setting.kind != "int") })

			kept = [value for value in gc.get_objects () if ((type (value).__name__ == "frame") and (value.f_code.co_filename == str (MODULE_PATH)))]

			assert kept == []

		finally:
			gc.enable ()

class TestSecondAudit:
	"""What the second audit of the 25th of December found."""

	def test_two_secrets_that_utf8_does_not_have_are_compared_without_an_error (self):
		value = SECRET + "\udcf1"

		assert Secret (value) == Secret (value)
		assert Secret (value) != Secret (SECRET)

	@pytest.mark.parametrize ("declare", [
		lambda: setting_list (setting_int (), default=["a"]), lambda: setting_list (default=["a"], min_items=2), lambda: setting_list (default=5),
		lambda: setting_list (default={"a": 1}), lambda: setting_list (default=["a", ""]), lambda: setting_choice (["a", "b"], default=" a ")
	])
	def test_the_default_of_a_list_and_of_a_choice_are_checked_too (self, declare):
		with pytest.raises ((TypeError, ValueError)):
			declare ()

	def test_a_long_text_that_is_not_a_number_is_rejected_at_once (self):
		started = time.monotonic ()

		assert problem (setting_float (), { "VALUE": "1" * 200000 + "x" }) == "is not a valid float"
		assert time.monotonic () - started < 1

	@pytest.mark.parametrize ("text, value", [("1.", 1.0), (".5", 0.5), ("1.5e3", 1500.0), ("-1E-2", -0.01), ("+0.0", 0.0)])
	def test_the_forms_of_a_number (self, text: str, value: float):
		assert one (setting_float (), { "VALUE": text }) == value

	def test_a_secret_is_not_replaced_by_a_setting_that_is_shown (self):
		with pytest.raises (TypeError):
			class Shown (Config):
				MONGO_URI = setting_str ()

		class Hidden (Config):
			MONGO_URI = setting_secret (required=False)

		assert Hidden.load (dict ()).MONGO_URI is None

	@pytest.mark.parametrize ("name", ["load", "describe"])
	def test_a_setting_does_not_take_the_name_of_what_reads_them (self, name: str):
		with pytest.raises (TypeError):
			type ("Named", (Settings,), { name: setting_str (default="x") })

	def test_a_default_that_fails_is_not_described (self):
		class Failing (Settings):
			VALUE = setting_list (default=lambda: 1 / 0)

		assert Failing.describe () == [{ "name": "VALUE", "kind": "list", "required": False, "default": None }]

class TestThirdAudit:
	"""What the third audit of the 25th of December found."""

	@pytest.mark.parametrize ("value", [SECRET.encode (), bytearray (SECRET.encode ()), 5, None, [SECRET]])
	def test_a_secret_is_a_text (self, value):
		with pytest.raises (TypeError) as raised:
			Secret (value)

		assert SECRET not in repr (raised.value)
		assert all (SECRET not in repr (getattr (raised.value, name, None)) for name in ("obj", "object", "args", "name"))

	def test_a_value_of_the_environment_that_is_not_a_text_is_a_problem_without_it (self):
		with pytest.raises (SettingsError) as raised:
			one (setting_secret (), { "VALUE": SECRET.encode () })

		assert raised.value.problems == (("VALUE", "is not a valid secret"),)
		assert (raised.value.__context__, raised.value.__cause__) == (None, None)

	def test_the_default_of_a_list_of_booleans (self):
		assert one (setting_list (setting_bool (), default=[True, False]), dict ()) == [True, False]
		assert one (setting_list (setting_bool ()), { "VALUE": "yes, 0" }) == [True, False]

		with pytest.raises (ValueError):
			setting_list (setting_int (), default=[True])

class TestFourthAudit:
	"""The minor findings of the fourth audit of the 25th of December."""

	@pytest.mark.parametrize ("path", [[SECRET], (SECRET,), {"a": SECRET}, 5, 3.5, True, None.__class__, object ()])
	def test_a_file_that_is_not_a_path_is_one_more_problem (self, path):
		with pytest.raises (SettingsError) as raised:
			Config.load ({ "MONGO_URI_FILE": path, "PORT": "x" })

		assert raised.value.problems == (("PORT", "is not a valid int"), ("MONGO_URI", "has a file that can not be read"))
		assert (raised.value.__context__, raised.value.__cause__) == (None, None)
		assert all (SECRET not in text for text in frames_texts (raised.value))

	def test_a_number_as_a_file_does_not_close_what_the_process_has_open (self, tmp_path):
		with open (tmp_path / "kept", "w") as kept:
			assert problem (setting_secret (), { "VALUE_FILE": kept.fileno () }) == "has a file that can not be read"

			kept.write ("still open")

	@pytest.mark.parametrize ("value", [SECRET.encode (), [SECRET]])
	def test_no_frame_keeps_what_was_not_a_secret (self, value):
		with pytest.raises (TypeError) as raised:
			Secret (value)

		texts = frames_texts (raised.value)

		assert texts
		assert all (SECRET not in text for text in texts)

	def test_the_default_of_a_list_has_the_type_of_its_items (self):
		with pytest.raises (ValueError):
			setting_list (setting_float (), default=[1])

		assert one (setting_list (setting_float (), default=[1.0, 2.5]), dict ()) == [1.0, 2.5]
