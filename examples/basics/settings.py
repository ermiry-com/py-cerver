"""The settings of a service, declared once and checked when it starts: every variable that is missing
or wrong is reported at once by its name, and the value of a secret is never printed.

	python3 examples/basics/settings.py
	curl http://localhost:8080/api/settings
	PORT=http DEBUG=maybe python3 examples/basics/settings.py        # both are reported, the service does not start
	API_KEY_FILE=/run/secrets/api_key python3 examples/basics/settings.py
"""

import sys

from cerver import cerver_init, cerver_end, cerver_run
from cerver.http import HTTP_STATUS_OK, REQUEST_METHOD_GET
from cerver.http import http_cerver_configuration, http_cerver_get, http_group
from cerver.http import http_response_json_send
from cerver.settings import Settings, SettingsError
from cerver.settings import setting_bool, setting_choice, setting_int, setting_list, setting_secret, setting_str

class Config (Settings):
	SERVICE_NAME = setting_str (default="settings")
	PORT = setting_int (default=8080, minimum=1, maximum=65535)
	THREADS = setting_int (default=4, minimum=1)
	DEBUG = setting_bool (default=False)
	RUNTIME = setting_choice (["development", "test", "production"], default="development")
	ORIGINS = setting_list (default=list)

	# from API_KEY, or from the file that API_KEY_FILE names
	API_KEY = setting_secret (required=False)

def main () -> int:
	try:
		config = Config.load ()

	except SettingsError as error:
		for name, reason in error.problems:
			print (f"{name} {reason}", file=sys.stderr)

		return 1

	# the secret is shown as ***
	print (config)

	cerver_init ()

	service = http_cerver_configuration (config.SERVICE_NAME, port=config.PORT, n_threads=config.THREADS)
	http_cerver = http_cerver_get (service)

	def settings (http_receive, request):
		"""GET /api/settings"""
		http_response_json_send (http_receive, HTTP_STATUS_OK, {"settings": Config.describe ()})

	http_group (http_cerver, "api/settings", REQUEST_METHOD_GET, settings)

	result = cerver_run (service)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
