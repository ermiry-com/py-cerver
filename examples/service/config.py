"""The settings of the service, declared once and checked when it starts: every variable that is
missing or wrong is reported at once by its name, and the service does not start.
"""

import ipaddress
import os
import sys

from cerver.settings import Settings, SettingsError
from cerver.settings import setting_bool, setting_int, setting_secret, setting_str

# the fewest bytes of the secret of the tokens: with HS256, one that can be guessed signs for any user
JWT_KEY_MINIMUM = 32

# the fewest characters of the key of the metrics
METRICS_KEY_MINIMUM = 32

# where MongoDB is in the machine of who develops, without users
MONGO_LOCAL = "mongodb://localhost:27017"

class Config (Settings):
	SERVICE_NAME = setting_str (default="notes")

	PORT = setting_int (default=8080, minimum=1, maximum=65535)
	CONNECTION_QUEUE = setting_int (default=64, minimum=1)
	RECEIVE_BUFFER_SIZE = setting_int (default=4096, minimum=1024)
	THREADS = setting_int (default=4, minimum=1)

	# the biggest body of a request in bytes, a power of two
	MAX_BODY_SIZE = setting_int (default=1 << 20, minimum=1024)

	# where the check of the container asks GET /health, only from the same container; without it there is none
	HEALTH_PORT = setting_int (default=None, minimum=1, maximum=65535)

	# the logins and the new accounts of each client in a second, and how many it can send at once
	ACCOUNTS_RATE = setting_int (default=5, minimum=1)
	ACCOUNTS_BURST = setting_int (default=10, minimum=1)

	# a service behind a proxy reads the client from X-Forwarded-For
	TRUSTED_PROXY = setting_str (default="127.0.0.0/8")

	# it can have a user and its password: from MONGO_URI, or from the file that MONGO_URI_FILE names
	MONGO_URI = setting_secret (required=False)
	MONGO_DATABASE = setting_str (default="notes")

	# how long the service waits for MongoDB before a request fails, in milliseconds
	MONGO_TIMEOUT = setting_int (default=2000, minimum=100)

	# the file with the secret that signs the tokens, the same one in every copy of the service
	JWT_KEY_FILE = setting_str ()

	# who signs the tokens and who they are for: a token of another service with the same secret is rejected
	TOKEN_ISSUER = setting_str (default="notes")
	TOKEN_AUDIENCE = setting_str (default="notes")

	# how long a token is accepted, in seconds
	TOKEN_SECONDS = setting_int (default=3600, minimum=60, maximum=86400)

	# how often the expired notes are removed, in seconds
	CLEANUP_INTERVAL = setting_int (default=60, minimum=1)

	# the key of who operates the service, for the admin routes of cerver: its metrics, its stats and its versions.
	# From METRICS_KEY, or from the file that METRICS_KEY_FILE names. Without it the service has none of them
	METRICS_KEY = setting_secret (required=False)

	# True to write each message of the log as a line of JSON, with the id and the trace of its request
	LOG_JSON = setting_bool (default=False)

	# True to answer the OpenAPI document of the routes in /api/openapi.json: it shows all of them
	OPENAPI = setting_bool (default=False)

def config_load () -> Config:
	"""Returns the settings of the environment, or ends the process with the name of each one that is wrong."""
	loaded, problems = None, []

	try:
		loaded = Config.load ()

	except SettingsError as error:
		problems = list (error.problems)

	# the cerver would fail later, and without the name of the variable
	key_file = os.environ.get ("JWT_KEY_FILE")
	if (key_file and ((not os.path.isfile (key_file)) or (not os.access (key_file, os.R_OK)))):
		problems.append (("JWT_KEY_FILE", "is not a file that can be read"))

	elif (key_file and (os.path.getsize (key_file) < JWT_KEY_MINIMUM)):
		problems.append (("JWT_KEY_FILE", f"has a secret of less than {JWT_KEY_MINIMUM} bytes"))

	if ((loaded is not None) and (loaded.METRICS_KEY is not None)):
		key = loaded.METRICS_KEY.reveal ()

		if (len (key) < METRICS_KEY_MINIMUM):
			problems.append (("METRICS_KEY", f"has less than {METRICS_KEY_MINIMUM} characters"))

		# it is compared with a header: a space or a line inside it could never match
		elif (not (key.isascii () and key.isprintable () and (" " not in key))):
			problems.append (("METRICS_KEY", "has a character that a header can not have"))

	try:
		ipaddress.ip_network (os.environ.get ("TRUSTED_PROXY", "127.0.0.0/8"))

	except ValueError:
		problems.append (("TRUSTED_PROXY", "is not a network like 172.28.0.0/24"))

	if (problems):
		for name, reason in problems:
			print (f"{name} {reason}", file=sys.stderr)

		sys.exit (1)

	return loaded

config = config_load ()

def mongo_uri () -> str:
	"""Returns the URI of MongoDB, that is only revealed to connect."""
	return config.MONGO_URI.reveal () if (config.MONGO_URI is not None) else MONGO_LOCAL
