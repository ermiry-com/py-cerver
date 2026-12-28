import pytest

from cerver import __version__
from cerver.http import HttpApp
from cerver.http import HttpAppError
from cerver.http import HttpContext
from cerver.http import HttpError
from cerver.http.routes import path_join
from cerver.lib import lib_version_key
from cerver.version import cerver_version

@pytest.mark.parametrize ("prefix, path, expected", [
	("", "", "/"), ("", "/", "/"), ("", "/items", "/items"), ("/api", "", "/api"),
	("/api/", "/items/", "/api/items"), ("api", ":id<objectid>", "/api/:id<objectid>")
])
def test_path_join (prefix, path, expected):
	assert (path_join (prefix, path) == expected)

def test_versions ():
	assert (__version__ == "2.0b-1")
	assert (lib_version_key (cerver_version ()) >= lib_version_key ("3.0b-34"))

def test_groups_inherit ():
	app = HttpApp (auth=lambda context: "app")
	items = app.group ("/items")
	admin = items.group ("/admin", auth=lambda context: "admin")

	first = app.before (lambda context: None)
	last = admin.before (lambda context: None)
	middle = items.before (lambda context: None)

	admin.get ("/:id") (lambda context: "")
	items.post (auth=lambda context: "route") (lambda context: "")
	app.put ("/plain") (lambda context: "")

	for route in app.routes:
		route.compile ()

	assert ([(route.method, route.path) for route in app.routes] == [
		("GET", "/items/admin/:id"), ("POST", "/items"), ("PUT", "/plain")
	])
	assert ([route.auth (None) for route in app.routes] == ["admin", "route", "app"])
	assert ([route.middlewares for route in app.routes] == [(first, middle, last), (first, middle), (first,)])

@pytest.mark.parametrize ("settings", [{"port": 0}, {"port": 70000}, {"threads": 0}, {"queue_size": 0}])
def test_app_invalid (settings):
	with pytest.raises (HttpAppError):
		HttpApp (**settings)

def test_method_unknown ():
	with pytest.raises (HttpAppError):
		HttpApp ().route ("FETCH", "/")

@pytest.mark.parametrize ("status", [200, 399, 600])
def test_error_status (status):
	with pytest.raises (ValueError):
		HttpError (status, "no")

def test_context_not_created ():
	with pytest.raises (TypeError):
		HttpContext ()
