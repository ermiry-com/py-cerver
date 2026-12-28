# 6. Deploy

The complete service runs here the way it does in production: in a container, without root, two
copies behind nginx, with its MongoDB. The files are in
[`examples/service/deployment`](../examples/service/deployment). These steps need Docker, and they
run from the root of the repository. Stop first the service of the last chapters, that has the
port 8080, and remove their MongoDB with `docker rm -f notes-mongo`: this deployment has its own.

## The image

The image of the service goes over the one of the examples, that has cerver and pycerver (it was
built in [the first chapter](01-install.md)):

<!-- guide: script deploy -->
```bash
docker build -f examples/service/Dockerfile -t ermiry/pycerver-notes:latest .
```

[Its Dockerfile](../examples/service/Dockerfile) installs the requirements of the service, copies
it, and changes to a user that is not root: the service listens on a port above 1024 and writes no
files, so it needs nothing else.

## The secrets

Both copies sign and validate tokens with the same secret, and have the same key for who reads
their metrics. They are created once, in files that the compose gives to them as secrets when they
start. **They are not in the image and not in the repository:** the folder of the keys is in
`.dockerignore` and in `.gitignore`, so no build and no commit takes it, and only you can enter it:

<!-- guide: script deploy -->
```bash
./examples/service/deployment/keys.sh
```

## Two copies behind nginx

<!-- guide: script deploy -->
```bash
docker compose -f examples/service/deployment/docker-compose.yml up -d --wait
```

`--wait` returns when every container is healthy. [The compose](../examples/service/deployment/docker-compose.yml)
has four services:

- **`mongo`,** with its data in a volume and without a port in the host: only the service talks
  to it. It has no users, which is only right while nothing else is in its network.
- **`api-1` and `api-2`,** the same image and the same settings. Their health check asks
  `GET /health` in a port of its own, `HEALTH_PORT`, that only the container reaches: cerver
  answers it from another thread, so a copy with every handler busy is still a healthy one.
- **`nginx`,** the only one with a port, `8080` and only in this machine. [Its configuration](../examples/service/deployment/nginx/default.conf)
  sends each request to one of the copies, and leaves one out for some seconds when it fails.

**This compose is plain HTTP, for your machine.** With a port open to anyone the passwords and the
tokens need TLS: a certificate in this nginx, or a proxy that ends TLS in front of it.

Check it from outside. [`check.py`](../examples/service/deployment/check.py) creates an account
and a note through nginx, reads the note several times so both copies answer, and saves the token:

<!-- guide: script deploy -->
```bash
python3 examples/service/deployment/check.py http://localhost:8080 /tmp/notes-check.json
```

## Its settings

[`config.py`](../examples/service/config.py) declares every variable of the service with its type
and its limits, and loads them when it starts. **A service with a wrong variable does not start,**
and it says all of them at once, by their names and never by their values:

<!-- guide: script deploy -->
```bash
docker run --rm -e PORT=http -e THREADS=0 ermiry/pycerver-notes:latest 2>&1 | sort > /tmp/notes-settings.txt || true
diff /tmp/notes-settings.txt - << 'TEXT'
JWT_KEY_FILE is missing
PORT is not a valid int
THREADS is below 1
TEXT
```

A secret, like the URI of a MongoDB with its password, is declared with `setting_secret ()`: it is
printed as `***`, and it can come from a file, in a variable with `_FILE` at the end of its name.

## One copy stops

<!-- guide: script deploy -->
```bash
docker compose -f examples/service/deployment/docker-compose.yml stop api-1
python3 examples/service/deployment/check.py http://localhost:8080 /tmp/notes-check.json
```

The second run reads the same note with the same token, now only from `api-2`. This is what the
shared secret and the shared database buy: **no copy remembers anything that the other one needs.**

`docker stop` sends `SIGTERM`. `cerver_run ()` stops accepting connections, waits up to 32 seconds
for the requests that are being answered, and exits with 0; the compose gives it 40 seconds with
`stop_grace_period`, so the kill never comes first. A copy that ended by itself says so:

<!-- guide: script deploy -->
```bash
test "$(docker inspect --format '{{.State.ExitCode}}' notes-api-1-1)" = "0"
```

To update the service, one copy at a time: create it again with the new image, wait until it is
healthy, and tell nginx to look for it again, because a new container can have another address and
nginx learned the ones of its copies when it started. Then the other copy, the same way.

A request that nginx could not send to the stopped copy goes to the other one. **A `POST` can still get
a 502 in that moment:** nginx keeps connections open with each copy, and it does not repeat a `POST`
that it wrote in one that was closing. Its client sends it again, with the key of the next section.

<!-- guide: script deploy -->
```bash
docker compose -f examples/service/deployment/docker-compose.yml up -d --no-deps --force-recreate --wait api-1
docker compose -f examples/service/deployment/docker-compose.yml exec -T nginx nginx -s reload < /dev/null
python3 examples/service/deployment/check.py http://localhost:8080 /tmp/notes-check.json
```

## A process that the service creates

The threads of cerver block `SIGINT` and `SIGTERM`, so a signal never interrupts a request. A process has what its thread
had blocked when it created it: **one that a handler creates does not stop with `terminate ()`,** only with `kill ()`,
unless its program unblocks them. A Ctrl+C in the terminal does not stop it either, and it can go on when the service
already ended. It happens with `subprocess`, and with the `fork` and the `spawn` of `multiprocessing`. Create them in the
threads of an executor that unblocks both signals when each one starts:

<!-- guide: file processes.py -->
```python
import signal
import subprocess

from concurrent.futures import ThreadPoolExecutor

STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM)

def signals_unblock () -> None:
	signal.pthread_sigmask (signal.SIG_UNBLOCK, STOP_SIGNALS)

processes = ThreadPoolExecutor (4, initializer=signals_unblock)

def process_run (command: list) -> int:
	"""Runs a program and returns its exit code, for a handler."""
	return processes.submit (subprocess.run, command, timeout=8).result ().returncode
```

<!-- guide: run -->
```bash
python3 -c 'from processes import process_run; print (process_run (["true"]), process_run (["false"]))'
```

<!-- guide: output -->
```text
0 1
```

**The `initializer` is what counts.** An executor creates its threads when it gets work, so without it the ones that a
handler starts block the signals too, also in an executor that is older than the cerver.

These threads can be the ones that get the signals of the service, that stops the same way. Use them only for the
processes: a signal can interrupt a call to a library of C that runs in one.

## A request that is sent twice

A phone that loses its connection does not know if its note was created, so it sends it again.
nginx does not repeat a `POST`, but clients do. With an `Idempotency-Key` header, the second
request gets the response of the first one and no second note:

<!-- guide: script deploy -->
```bash
API=http://localhost:8080/api
EMAIL=twice-$RANDOM@example.com
curl -s -o /dev/null $API/users -d "{\"email\": \"$EMAIL\", \"name\": \"Twice\", \"password\": \"a long password\"}"
TOKEN=$(curl -s $API/login -d "{\"email\": \"$EMAIL\", \"password\": \"a long password\"}" | python3 -c "import json, sys; print (json.load (sys.stdin)['token'])")
NOTES=$API/organizations/$(curl -s $API/organizations -H "Authorization: $TOKEN" -d '{"name": "Twice"}' | python3 -c "import json, sys; print (json.load (sys.stdin)['id'])")/notes

for attempt in 1 2 3; do
	curl -s $NOTES -H "Authorization: $TOKEN" -H "Idempotency-Key: note-1" -d '{"title": "once"}' > /dev/null
done

test "$(curl -s $NOTES -H "Authorization: $TOKEN" | python3 -c "import json, sys; print (json.load (sys.stdin)['count'])")" = "1"
```

The keys are kept in the MongoDB of the service, by [`once.py`](../examples/service/once.py), so
the three requests can be answered by different copies. Each key is of the user of its token. **It
is not "exactly once":** a copy that dies after it saved the note and before it answered runs the
retry again when its reservation ends; what can never be twice needs a unique index too.

## Behind a proxy

Three things of the service matter only here, in [`main.py`](../examples/service/main.py) and in the
[compose](../examples/service/deployment/docker-compose.yml):

- **Trusted proxies.** Behind nginx every connection comes from nginx. The service reads the
  client from `X-Forwarded-For` only when the connection comes from the network of `TRUSTED_PROXY`;
  from anywhere else the header is ignored, or any client could write its own address. And nginx,
  that is the first proxy, **replaces** the header with the address that it sees: it does not add
  to what the client sent. The compose gives its network a fixed subnet, and `TRUSTED_PROXY` is that
  one: with another, every request would be of the same client. With one more proxy in front of
  nginx, the client is whoever that proxy says, and nginx has to trust its header.
- **The limits of a client.** The limiter of the logins counts by client, which is the address
  that the service reads from the proxy. Each copy counts its own, so with two copies a client gets
  up to twice the rate.
- **Request ids.** nginx sends `X-Request-Id` and the service keeps it, so a line of the log of
  nginx and one of the service are the same request.

## Remove it

<!-- guide: script deploy -->
```bash
docker compose -f examples/service/deployment/docker-compose.yml down --volumes
rm /tmp/notes-check.json /tmp/notes-settings.txt
```

[`test.sh`](../examples/service/deployment/test.sh) does all of this chapter in a project of its
own and without a port in the host. It also stops the second copy, looks for the secrets inside
an image and sends logins until the service limits them: it is the test of the
deployment that the CI of pycerver runs.

Next: [measure it](07-measure.md).
