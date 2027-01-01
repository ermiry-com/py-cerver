# The pycerver guide

The chapters go in the order that a service is built: each one adds a piece to the one before it, and
the last ones run the complete service of [`examples/service`](../examples/service), with users,
organizations, their permissions and MongoDB.

| | Chapter | What you end with |
|---|---|---|
| 1 | [Install](01-install.md) | cerver and pycerver in your machine, and the repository with the examples |
| 2 | [The first route](02-first-route.md) | A service with a group of routes that return their data |
| 3 | [Validate](03-validate.md) | Requests with their query and their body checked, and every error answered at once |
| 4 | [Authenticate](04-authenticate.md) | A login that signs tokens, and routes that only a member of an organization can use |
| 5 | [Test](05-test.md) | Tests that send real requests to your service, with and without a database |
| 6 | [Deploy](06-deploy.md) | Two copies of the service behind nginx, where one is enough when the other stops |
| 7 | [Measure](07-measure.md) | A log in JSON with the trace of each request, and the metrics of the service |
| 8 | [From FastAPI and Flask](08-from-fastapi-flask.md) | The same service written three times, and what changes |
| 9 | [From pycerver 1.1](09-from-pycerver-1.1.md) | A service of the 1.1 that runs with the 1.2, and what its clients see |
| 10 | [Stop and load](10-stop-and-load.md) | A service that says that it is leaving, and that answers 503 in time when it has too many requests |
| 11 | [Cache](11-cache.md) | Answers that are computed once for each organization, and that a change invalidates |

Every block of code of this guide is run by the workflows of pycerver: the comment above each one says
how (see [`blocks.py`](blocks.py)). The ones of the first chapter install a release, so they run when
a release or a pre-release is published; the rest, in every pull request. A block that stops working fails its build, and it
is fixed or removed.
