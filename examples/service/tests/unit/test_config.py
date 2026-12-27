"""The settings that stop the service before it starts: each one by its name, and never with its value."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SERVICE = Path (__file__).resolve ().parent.parent.parent

def config_load (tmp_path, **environment) -> subprocess.CompletedProcess:
	"""Loads the settings of the service in another process, they are read once."""
	key = tmp_path / "jwt.key"
	key.write_text ("a" * 64)

	values = {name: value for name, value in os.environ.items () if (name not in ("METRICS_KEY", "OPENAPI"))}
	values.update ({"JWT_KEY_FILE": str (key)}, **environment)

	return subprocess.run (
		[sys.executable, "-c", "from config import config; print (config.METRICS_KEY)"],
		cwd=SERVICE, env=values, capture_output=True, text=True, timeout=30
	)

def test_the_settings_of_the_tests_are_good (tmp_path):
	loaded = config_load (tmp_path, METRICS_KEY="k" * 32)

	assert loaded.returncode == 0
	assert loaded.stdout.strip () == "***"

def test_the_key_of_the_metrics_is_optional (tmp_path):
	loaded = config_load (tmp_path)

	assert loaded.returncode == 0
	assert loaded.stdout.strip () == "None"

@pytest.mark.parametrize ("name, value, reason", [
	("METRICS_KEY", "k" * 31, "has less than 32 characters"),
	("METRICS_KEY", ("k" * 31) + " k", "has a character that a header can not have"),
	("METRICS_KEY", "", "is empty"),
	("PORT", "http", "is not a valid int"),
	("TRUSTED_PROXY", "everyone", "is not a network"),
	("JWT_KEY_FILE", "/nonexistent/jwt.key", "is not a file that can be read")
])
def test_a_wrong_setting_stops_the_service_by_its_name (tmp_path, name, value, reason):
	loaded = config_load (tmp_path, **{name: value})

	assert loaded.returncode == 1
	assert f"{name} {reason}" in loaded.stderr
	assert (not value) or (value not in loaded.stderr) or (name == "JWT_KEY_FILE")

def test_a_short_secret_of_the_tokens_stops_the_service (tmp_path):
	key = tmp_path / "short.key"
	key.write_text ("secret")

	loaded = config_load (tmp_path, JWT_KEY_FILE=str (key))

	assert loaded.returncode == 1
	assert "JWT_KEY_FILE has a secret of less than 32 bytes" in loaded.stderr
