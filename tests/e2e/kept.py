"""What the tests of a cache wait for: cerver keeps an answer when its handler ends, that is after it was sent."""

import time

from cerver.http import http_cerver_get
from cerver.http import http_cerver_metrics

STORED_METRIC = "cerver_http_cache_stored_total"

KEPT_SECONDS = 16
KEPT_POLL_SECONDS = 0.002

def kept_count (cerver: int, name: str) -> int:
	"""Returns how many answers a cache kept since its cerver started, the counter of its metrics."""
	series = f'{STORED_METRIC}{{cache="{name}"}} '
	values = [line for line in http_cerver_metrics (http_cerver_get (cerver)).splitlines () if (line.startswith (series))]
	assert len (values) == 1, f"the metrics do not have one {series}"

	return int (values[0][len (series):])

def kept_wait (cerver: int, name: str, before: int) -> None:
	"""Waits until a cache kept another answer after the ones that it had kept."""
	deadline = time.monotonic () + KEPT_SECONDS
	while (kept_count (cerver, name) <= before):
		assert time.monotonic () < deadline, f"the cache {name} did not keep the answer"
		time.sleep (KEPT_POLL_SECONDS)
