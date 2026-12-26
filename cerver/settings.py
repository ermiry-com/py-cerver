"""Checked settings of a service, read from the environment.

A service declares its variables once, in a subclass of Settings, and loads them when it
starts: every variable that is missing or wrong is reported at once, by its name and never
by its value. A secret is never printed, formatted or serialized.

This module uses only the standard library and nothing of the package.
"""

import hmac
import math
import os
import re
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

__all__ = [
	"SETTING_FILE_SUFFIX", "SETTING_SECRET_TEXT", "SETTING_LIST_SEPARATOR",
	"SETTING_TRUE", "SETTING_FALSE", "SETTING_REQUIRED",
	"SettingsError", "Secret", "Setting", "Settings",
	"setting_str", "setting_int", "setting_float", "setting_bool",
	"setting_secret", "setting_choice", "setting_list"
]

SETTING_FILE_SUFFIX = "_FILE"
SETTING_SECRET_TEXT = "***"
SETTING_LIST_SEPARATOR = ","

SETTING_TRUE = ("true", "1", "yes")
SETTING_FALSE = ("false", "0", "no")

# the default of a variable that must be set
SETTING_REQUIRED = object ()

SETTING_KIND_STR = "str"
SETTING_KIND_INT = "int"
SETTING_KIND_FLOAT = "float"
SETTING_KIND_BOOL = "bool"
SETTING_KIND_SECRET = "secret"
SETTING_KIND_CHOICE = "choice"
SETTING_KIND_LIST = "list"

SETTING_INT_PATTERN = re.compile (r"[+-]?[0-9]+", re.ASCII)
SETTING_FLOAT_PATTERN = re.compile (r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?", re.ASCII)

# the only spaces that are removed around a value
SETTING_SPACES = " \t\r\n"

SETTING_ENCODING = "utf-8"

# a value of the environment can have bytes that are not utf-8, they are compared as they came
SETTING_ENCODING_ERRORS = "surrogatepass"

# the names that a class of settings uses itself
SETTING_RESERVED = ("load", "describe")

# of a file: the mark at its start is not part of the value
SETTING_FILE_ENCODING = "utf-8-sig"

class SettingProblem (Exception):
	"""What is wrong with one variable, that never has its value."""

class SettingsError (Exception):
	"""Raised by Settings.load () with every variable that is wrong.

	Attributes:
		problems: A tuple of (name, reason), in the order of their declaration.
	"""

	def __init__ (self, problems: Iterable[Tuple[str, str]]):
		problems = tuple ((name, reason) for name, reason in problems)

		super ().__init__ ("; ".join (f"{name} {reason}" for name, reason in problems))

		self.problems = problems

	def __reduce__ (self) -> tuple:
		return (type (self), (self.problems,))

class Secret:
	"""A value that is never printed, formatted or serialized, reveal () returns it."""

	__slots__ = ("__value",)

	def __init__ (self, value: str):
		# the error of another type would have the value in it, and neither does the frame of this one
		if (not isinstance (value, str)):
			value = None

			raise TypeError ("A secret is a text")

		self.__value = value

	def reveal (self) -> str:
		"""Returns the value of the secret."""
		return self.__value

	def __repr__ (self) -> str:
		return SETTING_SECRET_TEXT

	def __str__ (self) -> str:
		return SETTING_SECRET_TEXT

	def __format__ (self, spec: str) -> str:
		return SETTING_SECRET_TEXT

	def __eq__ (self, other: Any) -> bool:
		if (not isinstance (other, Secret)):
			return NotImplemented

		return hmac.compare_digest (
			self.__value.encode (SETTING_ENCODING, SETTING_ENCODING_ERRORS), other.reveal ().encode (SETTING_ENCODING, SETTING_ENCODING_ERRORS)
		)

	__hash__ = None

	def __reduce_ex__ (self, protocol: Any):
		raise TypeError ("A secret can not be serialized")

	def __getstate__ (self):
		raise TypeError ("A secret can not be serialized")

def setting_text (name: str, environ: Mapping[str, str]) -> Optional[str]:
	"""Returns the text of a variable, from itself or from the file that NAME_FILE names.

	Only one new line is removed from the end of a file.

	Args:
		name: The name of the variable.
		environ: The environment.

	Returns:
		The text, None when neither of the two is set.

	Raises:
		SettingProblem: If both are set, or the file is empty or can not be read.
	"""
	value = environ.get (name)
	path = environ.get (name + SETTING_FILE_SUFFIX)

	if (path is None):
		return value

	if (value is not None):
		raise SettingProblem (f"and {name}{SETTING_FILE_SUFFIX} are both set")

	# a number would be read as a file that the process already has open, and closed
	if (not isinstance (path, str)):
		raise SettingProblem ("has a file that can not be read")

	problem = None

	try:
		with open (path, "r", encoding=SETTING_FILE_ENCODING, newline="") as file:
			value = file.read ()

	except (OSError, ValueError):
		problem = SettingProblem ("has a file that can not be read")

	# raised out of the except: the original error has the path, and is not chained
	if (problem is not None):
		raise problem

	if (value.endswith ("\r\n")):
		value = value[:-2]

	elif (value.endswith ("\n")):
		value = value[:-1]

	if (not value):
		raise SettingProblem ("has an empty file")

	return value

class Setting:
	"""One variable of a Settings class, made by the setting_* functions.

	Attributes:
		kind: The name of its type.
		convert: The function that makes its value from its text, it raises with a wrong one.
		default: Its value when it is not set, SETTING_REQUIRED when it must be; a callable is called.
		secret: True when its value is never shown.
	"""

	def __init__ (self, kind: str, convert: Callable[[str], Any], default: Any=SETTING_REQUIRED, secret: bool=False):
		self.kind = kind
		self.convert = convert
		self.default = default
		self.secret = secret

	@property
	def required (self) -> bool:
		return self.default is SETTING_REQUIRED

	def default_value (self) -> Any:
		"""Returns the default, a new one each time when it was given as a callable."""
		return self.default () if (callable (self.default)) else self.default

	def read (self, name: str, environ: Mapping[str, str]) -> Any:
		"""Returns the value of the variable in an environment.

		Raises:
			SettingProblem: If it is missing or wrong, without its text.
		"""
		text = setting_text (name, environ)

		if (text is None):
			if (self.required):
				raise SettingProblem ("is missing")

			return self.read_default ()

		# only an environment of the application has them
		if (not isinstance (text, str)):
			text = None

			raise SettingProblem (f"is not a valid {self.kind}")

		reason = None
		value = None

		try:
			value = self.convert (text)

		except SettingProblem as failure:
			reason = str (failure)

		except Exception:
			reason = f"is not a valid {self.kind}"

		# raised out of the except, as a new error: the original one has the frames with the text, and is not chained nor kept
		if (reason is not None):
			text = None

			raise SettingProblem (reason)

		return value

	def read_default (self) -> Any:
		"""Returns the default of a variable that is not set.

		Raises:
			SettingProblem: If the function that makes it fails.
		"""
		failed = False
		value = None

		try:
			value = self.default_value ()

		except Exception:
			failed = True

		if (failed):
			raise SettingProblem ("has a default that failed")

		return value

def setting_default_check (default: Any, kinds: tuple, convert: Callable[[Any], Any]) -> None:
	"""Checks the default of a setting when it is declared: it has the type of its kind and its setting would take it.

	Raises:
		TypeError: If it is of another type.
		ValueError: If its setting would reject it.
	"""
	if ((default is SETTING_REQUIRED) or (default is None) or (callable (default))):
		return

	if ((isinstance (default, bool) and (bool not in kinds)) or (not isinstance (default, kinds))):
		raise TypeError ("The default of a setting has the type of its kind")

	reason = None

	try:
		convert (default)

	except SettingProblem as failure:
		reason = str (failure)

	if (reason is not None):
		raise ValueError (f"The default of a setting {reason}")

def setting_in_range (value: Any, minimum: Any, maximum: Any) -> Any:
	if ((minimum is not None) and (value < minimum)):
		raise SettingProblem (f"is below {minimum}")

	if ((maximum is not None) and (value > maximum)):
		raise SettingProblem (f"is above {maximum}")

	return value

def setting_str (default: Any=SETTING_REQUIRED, empty: bool=False, max_len: Optional[int]=None) -> Setting:
	"""A text, as it is set.

	Args:
		default: The value when it is not set; without one the variable is required.
		empty: Whether an empty text is good.
		max_len: The most characters.
	"""
	def convert (text: str) -> str:
		if ((not text) and (not empty)):
			raise SettingProblem ("is empty")

		if ((max_len is not None) and (len (text) > max_len)):
			raise SettingProblem (f"is longer than {max_len}")

		return text

	setting_default_check (default, (str,), lambda value: convert (value) if (value) else value)

	return Setting (SETTING_KIND_STR, convert, default)

def setting_int (default: Any=SETTING_REQUIRED, minimum: Optional[int]=None, maximum: Optional[int]=None) -> Setting:
	"""An integer in base 10, between minimum and maximum."""
	def convert (text: str) -> int:
		text = text.strip (SETTING_SPACES)

		if (SETTING_INT_PATTERN.fullmatch (text) is None):
			raise SettingProblem (f"is not a valid {SETTING_KIND_INT}")

		return setting_in_range (int (text), minimum, maximum)

	setting_default_check (default, (int,), lambda value: setting_in_range (value, minimum, maximum))

	return Setting (SETTING_KIND_INT, convert, default)

def setting_float (default: Any=SETTING_REQUIRED, minimum: Optional[float]=None, maximum: Optional[float]=None) -> Setting:
	"""A finite number, between minimum and maximum."""
	def convert (text: str) -> float:
		text = text.strip (SETTING_SPACES)

		if (SETTING_FLOAT_PATTERN.fullmatch (text) is None):
			raise SettingProblem (f"is not a valid {SETTING_KIND_FLOAT}")

		return finite (float (text))

	def finite (value: float) -> float:
		if (not math.isfinite (value)):
			raise SettingProblem (f"is not a valid {SETTING_KIND_FLOAT}")

		return setting_in_range (value, minimum, maximum)

	setting_default_check (default, (int, float), finite)

	return Setting (SETTING_KIND_FLOAT, convert, default)

def setting_bool (default: Any=SETTING_REQUIRED) -> Setting:
	"""A boolean: true, 1 or yes, and false, 0 or no, in any case. Anything else is wrong."""
	def convert (text: str) -> bool:
		text = text.strip (SETTING_SPACES).lower ()

		if (text in SETTING_TRUE):
			return True

		if (text in SETTING_FALSE):
			return False

		raise SettingProblem (f"is not a valid {SETTING_KIND_BOOL}")

	setting_default_check (default, (bool,), lambda value: value)

	return Setting (SETTING_KIND_BOOL, convert, default)

def setting_secret (required: bool=True) -> Setting:
	"""A Secret. It has no default: one that is not required and not set is None."""
	def convert (text: str) -> Secret:
		if (not text.strip ()):
			raise SettingProblem ("is empty")

		return Secret (text)

	return Setting (SETTING_KIND_SECRET, convert, SETTING_REQUIRED if (required) else None, secret=True)

def setting_choice (options: Sequence[str], default: Any=SETTING_REQUIRED) -> Setting:
	"""One of the texts of options."""
	options = tuple (options)

	def convert (text: str) -> str:
		text = text.strip (SETTING_SPACES)

		if (text not in options):
			raise SettingProblem (f"is not one of {', '.join (options)}")

		return text

	if ((isinstance (default, str)) and (default not in options)):
		raise ValueError ("The default of a choice is one of its options")

	setting_default_check (default, (str,), convert)

	return Setting (SETTING_KIND_CHOICE, convert, default)

def setting_list (
	item: Optional[Setting]=None, default: Any=SETTING_REQUIRED, separator: str=SETTING_LIST_SEPARATOR,
	min_items: int=0, max_items: Optional[int]=None
) -> Setting:
	"""A list of values split by separator, an empty text is an empty list.

	Args:
		item: The setting that converts each item, setting_str () when None. Its default is not used.
		default: The value when it is not set; a list is copied in each load. Each item has the type that its setting
			makes, so the members of a StrEnum or an IntEnum are not good.
		separator: The text between two items.
		min_items: The least items.
		max_items: The most items.
	"""
	item = item if (item is not None) else setting_str ()

	if (item.secret):
		raise TypeError ("A list can not have secrets")

	if (not separator):
		raise ValueError ("A list needs its separator")


	def convert (text: str) -> list:
		values = [item.convert (part.strip (SETTING_SPACES)) for part in text.split (separator)] if (text.strip (SETTING_SPACES)) else list ()

		if (len (values) < min_items):
			raise SettingProblem (f"has less than {min_items} items")

		if ((max_items is not None) and (len (values) > max_items)):
			raise SettingProblem (f"has more than {max_items} items")

		return values

	if ((default is SETTING_REQUIRED) or (default is None) or (callable (default))):
		return Setting (SETTING_KIND_LIST, convert, default)

	if (not isinstance (default, (list, tuple))):
		raise TypeError ("The default of a list is a list")

	items = tuple (default)

	# each item is what its setting would make from its own text
	if ((len (items) < min_items) or ((max_items is not None) and (len (items) > max_items))):
		raise ValueError ("The default of a list has the items that its limits take")

	for value in items:
		good = False

		try:
			made = item.convert (str (value))

			good = (type (made) is type (value)) and (made == value)

		except Exception:
			pass

		if (not good):
			raise ValueError ("The default of a list has the items that its setting takes")

	return Setting (SETTING_KIND_LIST, convert, lambda: list (items))

def setting_described (setting: Setting) -> Any:
	"""Returns the default of a setting for its description, None when the function that makes it fails."""
	value = None

	try:
		value = setting.default_value ()

	except Exception:
		pass

	return value

def settings_read (settings: Mapping[str, Setting], environ: Mapping[str, str]) -> Tuple[Dict[str, Any], List[Tuple[str, str]]]:
	"""Reads every setting from an environment.

	Returns:
		The values of the good ones by name, and (name, reason) of each wrong one.
	"""
	values = dict ()
	problems = list ()

	for name, setting in settings.items ():
		reason = None

		try:
			values[name] = setting.read (name, environ)

		except SettingProblem as problem:
			reason = str (problem)

		if (reason is not None):
			problems.append ((name, reason))

	return values, problems

class Settings:
	"""The settings of a service: a subclass declares them, load () reads and checks them.

	```python
	class Config (Settings):
		PORT = setting_int (default=5000, minimum=1, maximum=65535)
		DEBUG = setting_bool (default=False)
		MONGO_URI = setting_secret ()

	config = Config.load ()
	```

	A loaded object can not be changed, and repr () shows its secrets as ***.
	"""

	__settings__: Dict[str, Setting] = dict ()

	def __init_subclass__ (cls, **kwargs: Any):
		super ().__init_subclass__ (**kwargs)

		settings = dict ()

		for base in reversed (cls.__mro__):
			for name, value in vars (base).items ():
				if (isinstance (value, Setting)):
					if (name in SETTING_RESERVED):
						raise TypeError (f"A class of settings uses the name {name} itself")

					if ((name in settings) and (settings[name].secret) and (not value.secret)):
						raise TypeError (f"The secret {name} can only be replaced by another secret")

					settings[name] = value

				elif (name in settings):
					raise TypeError (f"The setting {name} can only be replaced by another setting")

		for name in settings:
			if ((name + SETTING_FILE_SUFFIX) in settings):
				raise TypeError (f"The setting {name}{SETTING_FILE_SUFFIX} has the name of the file of {name}")

		cls.__settings__ = settings

	def __init__ (self, values: Mapping[str, Any]):
		for name in type (self).__settings__:
			object.__setattr__ (self, name, values[name])

	@classmethod
	def load (cls, environ: Optional[Mapping[str, str]]=None) -> "Settings":
		"""Reads every setting, from os.environ when no environment is given.

		Raises:
			SettingsError: With every variable that is missing or wrong, by name and without values.
		"""
		values, problems = settings_read (cls.__settings__, os.environ if (environ is None) else environ)

		if (problems):
			# nothing with a value stays in the frame of the error
			environ = None
			values = None

			raise SettingsError (problems)

		return cls (values)

	@classmethod
	def describe (cls) -> List[Dict[str, Any]]:
		"""Returns the name, kind, required and default of each setting, for the documentation."""
		return [
			{
				"name": name, "kind": setting.kind, "required": setting.required,
				"default": None if ((setting.required) or (setting.secret)) else setting_described (setting)
			}
			for name, setting in cls.__settings__.items ()
		]

	def __setattr__ (self, name: str, value: Any):
		raise AttributeError ("The settings can not be changed")

	def __delattr__ (self, name: str):
		raise AttributeError ("The settings can not be changed")

	def __repr__ (self) -> str:
		values = ", ".join (
			f"{name}={SETTING_SECRET_TEXT if (setting.secret) else repr (getattr (self, name))}" for name, setting in type (self).__settings__.items ()
		)

		return f"{type (self).__name__} ({values})"
