import json
import socket
import subprocess

import pytest

from cerver.http import HttpAppError
from cerver.http import HttpError

from shared import fetch
from shared import fetch_json

ITEM_ID = "0123456789abcdef01234567"

def test_params_and_query (make_app):
	app = make_app (request_id=True)
	items = app.group ("/api/items")

	@items.get ("/:id<objectid>")
	def item_get (context):
		return {
			"id": context.params["id"], "query": context.query, "method": context.method, "path": context.path,
			"string": context.query_string, "ip": context.client_ip, "peer": context.peer_ip,
			"secure": context.is_secure, "gone": context.client_is_gone, "request": context.id
		}

	app.start ()

	status, value = fetch_json (
		app, f"/api/items/{ITEM_ID}?a=1&b=caf%C3%A9&a=2", headers={"X-Request-Id": "test-1"}
	)

	assert (status == 200)
	assert (value == {
		"id": ITEM_ID, "query": {"a": "1", "b": "café"}, "method": "GET", "path": f"/api/items/{ITEM_ID}",
		"string": "a=1&b=caf%C3%A9&a=2", "ip": "127.0.0.1", "peer": "127.0.0.1",
		"secure": False, "gone": False, "request": "test-1"
	})

	assert (fetch (app, "/api/items/nope")[0] == 404)
	assert (fetch (app, "/api/other")[0] == 404)
	assert (fetch (app, f"/api/items/{ITEM_ID}", "DELETE")[0] == 405)

def test_bodies (make_app):
	app = make_app ()

	app.post ("/json") (lambda context: {"value": context.json (), "type": context.header ("Content-Type")})
	app.post ("/size") (lambda context: {"size": len (context.body), "copy": len (context.body_copy ())})
	app.post ("/form") (lambda context: context.form)
	app.post ("/echo") (lambda context: context.body)

	app.start ()

	assert (fetch_json (app, "/json", "POST", '{"a": [1, "ñ"]}'.encode (), {"Content-Type": "application/json"}) == (
		200, {"value": {"a": [1, "ñ"]}, "type": "application/json"}
	))
	assert (fetch_json (app, "/size", "POST", b"x" * 300000) == (200, {"size": 300000, "copy": 300000}))
	assert (fetch_json (app, "/size", "POST", b"") == (200, {"size": 0, "copy": 0}))
	assert (fetch_json (
		app, "/form", "POST", "a=1&b=dos+tres", {"Content-Type": "application/x-www-form-urlencoded"}
	) == (200, {"a": "1", "b": "dos tres"}))

	data = bytes (range (256)) * 64
	assert (fetch (app, "/echo", "POST", data)[2] == data)

def test_json_invalid (make_app):
	app = make_app ()

	@app.post ("/json")
	def handler (context):
		try:
			return context.json ()

		except ValueError as error:
			raise HttpError (400, "Bad JSON!") from error

	app.start ()

	assert (fetch_json (app, "/json", "POST", "{") == (400, {"error": "Bad JSON!"}))

def test_responses (make_app, tmp_path):
	path = tmp_path / "file.txt"
	path.write_text ("the file")

	app = make_app ()

	app.get ("/text") (lambda context: "hola ñ")
	app.get ("/list") (lambda context: [1, None, "é"])
	app.get ("/bytes") (lambda context: context.send_bytes (b"\x00\x01", "image/png", status=201))
	app.get ("/array") (lambda context: bytearray (b"abc"))
	app.get ("/file") (lambda context: context.send_file (path))
	app.get ("/missing") (lambda context: context.send_file (str (tmp_path / "none")))

	@app.get ("/headers")
	def headers (context):
		context.status = 202
		context.set_header ("X-One", "1")
		context.add_header ("Set-Cookie", "a=1")
		context.add_header ("Set-Cookie", "b=2")

		return {}

	@app.get ("/types")
	def types (context):
		values = {"text": "<h1>ñ</h1>", "json": {"a": 1}, "bytes": b"<svg/>", "empty": "", "given": None}
		context.set_header ("content-type", "text/html")
		if ("given" in context.query):
			context.send_bytes (b"a", "image/png")

		if ("empty" in context.query):
			context.status = 204

		return next (values[name] for name in context.query)

	app.start ()

	for url, content_type, expected in (
		("/types?text=1", "text/html", "<h1>ñ</h1>"), ("/types?json=1", "text/html", '{"a":1}'),
		("/types?bytes=1", "text/html", "<svg/>"), ("/types?given=1", "image/png", "a")
	):
		status, found, data = fetch (app, url)
		assert ((status, found.get_all ("Content-Type"), data.decode ()) == (200, [content_type], expected))

	assert (fetch (app, "/types?empty=1")[::2] == (204, b""))
	assert (fetch (app, "/types?json=1", "HEAD")[1]["Content-Length"] == "7")

	status, found, data = fetch (app, "/text")
	assert ((status, data.decode ()) == (200, "hola ñ"))
	assert (found["Content-Type"].startswith ("text/plain"))

	status, found, data = fetch (app, "/list")
	assert ((status, data.decode ()) == (200, '[1,null,"é"]'))
	assert (found["Content-Type"].startswith ("application/json"))

	status, found, data = fetch (app, "/bytes")
	assert ((status, found.get_all ("Content-Type"), data) == (201, ["image/png"], b"\x00\x01"))

	assert (fetch (app, "/array")[2] == b"abc")

	assert (fetch (app, "/file")[::2] == (200, b"the file"))
	assert (fetch (app, "/missing")[0] == 404)

	status, found, _ = fetch (app, "/headers")
	assert ((status, found["X-One"], found.get_all ("Set-Cookie")) == (202, "1", ["a=1", "b=2"]))

	status, found, data = fetch (app, "/text", "HEAD")
	assert ((status, found["Content-Length"], data) == (200, "7", b""))

@pytest.mark.parametrize ("proxies, expected", [
	((), "127.0.0.1"), (["127.0.0.0/8"], "203.0.113.7"), ("127.0.0.1", "203.0.113.7"), (["10.0.0.0/8"], "127.0.0.1")
])
def test_trusted_proxies (make_app, proxies, expected):
	app = make_app (trusted_proxies=proxies)
	app.get ("/") (lambda context: [context.client_ip, context.peer_ip])
	app.start ()

	assert (fetch_json (app, "/", headers={"X-Forwarded-For": "198.51.100.1, 203.0.113.7"}) == (
		200, [expected, "127.0.0.1"]
	))

def test_trusted_proxy_invalid (make_app):
	with pytest.raises (HttpAppError):
		make_app (trusted_proxies=["proxy"]).start ()

def test_values_invalid (make_app):
	app = make_app ()

	calls = {
		"status": (lambda context: setattr (context, "status", 700), ValueError),
		"send_status": (lambda context: context.send_text ("a", 100), ValueError),
		"send_text": (lambda context: context.send_text (b"a"), TypeError),
		"send_bytes": (lambda context: context.send_bytes (5), TypeError),
		"send_json": (lambda context: context.send_json (object ()), TypeError),
		"header": (lambda context: context.set_header ("X-Bad", "a\r\nX-Other: 1"), ValueError)
	}

	@app.get ("/:name")
	def handler (context):
		call, error = calls[context.params["name"]]
		with pytest.raises (error):
			call (context)

		assert (not context.is_answered)

		return "raised"

	app.start ()

	for name in calls:
		assert (fetch (app, f"/{name}")[::2] == (200, b"raised")), name

def test_auth_and_middlewares (make_app):
	order = []

	def auth (context):
		order.append ("auth")
		return {"name": "ana"} if (context.header ("Authorization") == "yes") else None

	app = make_app ()
	private = app.group ("/private", auth=auth)

	@app.before
	def first (context):
		order.append ("first")
		context.state = ["first"]

	@private.before
	def second (context):
		order.append ("second")
		if ("stop" in context.query):
			context.status = 403
			return {"error": "stopped"}

	@private.get ()
	def handler (context):
		order.append ("handler")
		return {"user": context.user, "state": context.state}

	app.get ("/open") (lambda context: {"user": context.user})

	app.start ()

	assert (fetch_json (app, "/private") == (401, {"error": "Failed to authenticate!"}))
	assert (order == ["auth"])

	order.clear ()
	assert (fetch_json (app, "/private", headers={"Authorization": "yes"}) == (
		200, {"user": {"name": "ana"}, "state": ["first"]}
	))
	assert (order == ["auth", "first", "second", "handler"])

	order.clear ()
	assert (fetch_json (app, "/private?stop=1", headers={"Authorization": "yes"}) == (403, {"error": "stopped"}))
	assert (order == ["auth", "first", "second"])

	assert (fetch_json (app, "/open") == (200, {"user": None}))

def test_handler_failures (make_app, caplog):
	app = make_app (threads=1)

	def fail (error):
		raise error

	def answered (context):
		context.send_text ("lost", 201)
		raise KeyError ("late")

	app.get ("/error") (lambda context: fail (RuntimeError ("secret")))
	app.get ("/exit") (lambda context: fail (SystemExit (1)))
	app.get ("/keyboard") (lambda context: fail (KeyboardInterrupt ()))
	app.get ("/none") (lambda context: None)
	app.get ("/answered") (answered)
	app.get ("/http") (lambda context: fail (HttpError (409, "Busy!")))
	app.get ("/twice") (lambda context: (context.send_text ("one"), context.send_text ("two")))
	app.get ("/fine") (lambda context: "fine")

	app.start ()

	for path in ("/error", "/exit", "/keyboard", "/none", "/answered", "/twice"):
		assert (fetch_json (app, path) == (500, {"error": "Internal error!"})), path

	assert (fetch_json (app, "/http") == (409, {"error": "Busy!"}))
	assert (fetch (app, "/fine")[2] == b"fine")

	assert ("RuntimeError: secret" in caplog.text)
	assert ("did not answer" in caplog.text)

def test_http2 (make_app):
	app = make_app (http2=True)
	app.post ("/echo/:name") (lambda context: {"name": context.params["name"], "body": context.json ()})
	app.start ()

	result = subprocess.run (
		[
			"curl", "-sS", "--http2-prior-knowledge", "-d", '{"a": 1}', "-w", "\n%{http_version} %{http_code}",
			f"http://127.0.0.1:{app.port}/echo/ana"
		], capture_output=True, text=True, timeout=30, check=True, env={"PATH": "/usr/bin:/bin"}
	)
	body, version = result.stdout.split ("\n")

	assert (json.loads (body) == {"name": "ana", "body": {"a": 1}})
	assert (version == "2 200")

def test_health (make_app):
	app = make_app (health="/health", ready="/ready")
	app.start ()

	assert (fetch (app, "/health")[0] == 200)
	assert (fetch (app, "/ready")[0] == 200)

def test_max_body_size (make_app):
	app = make_app (max_body_size=100)
	app.post ("/") (lambda context: "in")
	app.start ()

	assert (fetch (app, "/", "POST", b"x" * 100)[0] == 200)
	assert (fetch (app, "/", "POST", b"x" * 101)[0] == 413)

def test_start_failures (make_app):
	with socket.create_server (("127.0.0.1", 0)) as listener:
		with pytest.raises (HttpAppError):
			make_app (port=listener.getsockname ()[1]).start ()

	first = make_app ()
	first.start ()

	with pytest.raises (HttpAppError):
		first.start ()

	with pytest.raises (HttpAppError):
		first.get ("/late") (lambda context: "")

	repeated = make_app ()
	repeated.get ("/a") (lambda context: "")
	repeated.get ("/a") (lambda context: "")
	with pytest.raises (HttpAppError):
		repeated.start ()

	with pytest.raises (HttpAppError):
		make_app (host="nowhere").start ()
