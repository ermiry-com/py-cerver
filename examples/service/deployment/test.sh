#!/bin/bash
# the test of the deployment: both copies answer with the same token, and one is enough when the other stops
# it uses its own project, without a port in the host: the checks run in a container of its network
#
#	docker build -f examples/service/Dockerfile -t ermiry/pycerver-notes:latest .
#	./examples/service/deployment/test.sh

cd "$(dirname "$0")" || exit 1

PROJECT="${NOTES_TEST_PROJECT:-notes-test}"
IMAGE="${NOTES_IMAGE:-ermiry/pycerver-notes:latest}"
STATE="/tmp/state.json"

./keys.sh > /dev/null || exit 1

# the secrets are given to the containers when they start, they are never inside an image: one is built now,
# with the secrets already in their folder, and their content is looked for in all of it
docker build -q -t "${PROJECT}-context" -f - ../../.. > /dev/null << DOCKER || exit 1
FROM ${IMAGE}
USER 0
COPY ./examples /context
DOCKER

docker run --rm --entrypoint sh -v "${PWD}/keys/jwt.key:/tmp/secret:ro" -v "${PWD}/keys/metrics.key:/tmp/metrics:ro" "${PROJECT}-context" \
	-c 'test -f /context/service/main.py && test -s /tmp/secret && test -s /tmp/metrics || exit 2; grep -r -l -F -f /tmp/secret -f /tmp/metrics /context /home 2> /dev/null | grep -q .'
found=$?

docker rmi "${PROJECT}-context" > /dev/null 2>&1

# 0 is a file with the secret, 1 is none, and anything else is a search that did not run or found no service
if [ ${found} -ne 1 ]; then
	echo "The image has a secret inside, or it could not be searched (${found})"
	exit 1
fi

# its own subnet: the one of the deployment can be in use, by a deployment that is up in this machine
SUBNET="${NOTES_TEST_SUBNET:-172.29.0.0/24}"

cat > docker-compose.test.yml << YAML
services:
  api-1:
    image: ${IMAGE}
    environment:
      TRUSTED_PROXY: ${SUBNET}
  api-2:
    image: ${IMAGE}
    environment:
      TRUSTED_PROXY: ${SUBNET}
  nginx:
    ports: !reset []
  check:
    image: ${IMAGE}
    command: sleep 600
    secrets:
      - metrics_key
    volumes:
      - ./check.py:/check.py:ro
    stop_grace_period: 1s
networks:
  default:
    ipam:
      config: !override
        - subnet: ${SUBNET}
YAML

compose () {
	docker compose -p "${PROJECT}" -f docker-compose.yml -f docker-compose.test.yml "$@"
}

check () {
	compose exec -T check python3 /check.py http://nginx "${STATE}"
}

finish () {
	result=$?
	if [ ${result} -ne 0 ]; then compose logs --tail 30 api-1 api-2 nginx; fi
	compose down --volumes --timeout 5 > /dev/null 2>&1
	rm -f docker-compose.test.yml
	exit ${result}
}

trap finish EXIT

compose up -d --wait || exit 1

echo "Both copies:" && check || exit 1

# each copy validates a token that it may not have signed
for copy in api-1 api-2; do
	compose exec -T check python3 /check.py "http://${copy}:5000" "${STATE}" > /dev/null || { echo "${copy} rejects the token"; exit 1; }
done

compose stop api-1 > /dev/null 2>&1
echo "Without api-1:" && check || exit 1

compose start api-1 > /dev/null 2>&1
compose up -d --wait api-1 > /dev/null 2>&1
compose stop api-2 > /dev/null 2>&1
echo "Without api-2:" && check || exit 1

# the health of a copy is not in the port of its clients, and the service limits the logins of each one
compose exec -T check python3 -c "
import urllib.error, urllib.request
def status (path, data=None):
	try:
		return urllib.request.urlopen (urllib.request.Request ('http://nginx' + path, data=data), timeout=10).status
	except urllib.error.HTTPError as error:
		return error.code
assert status ('/health') == 404, 'the health is public'
assert status ('/api/cerver/metrics') == 404, 'the metrics are public'
assert status ('/api/cerver/metrics/') == 404, 'the metrics are public with a slash at their end'
assert status ('/api/cerver/info') == 404, 'the admin routes are public'
assert status ('/api/cerver/stats') == 404, 'the admin routes are public'
assert status ('/version/cerver/metrics') == 404, 'the admin routes are public under another route'

# inside the network a copy answers them, only with the key of who operates the service
def copy (headers):
	try:
		return urllib.request.urlopen (urllib.request.Request ('http://api-1:5000/api/cerver/metrics', headers=headers), timeout=10).status
	except urllib.error.HTTPError as error:
		return error.code
assert copy ({}) == 401, 'a copy answers its metrics without a key'
assert copy ({'X-Metrics-Key': 'a' * 64}) == 401, 'a copy answers its metrics with any key'
assert copy ({'X-Metrics-Key': open ('/run/secrets/metrics_key').read ().strip ()}) == 200, 'a copy has no metrics'
assert 429 in [status ('/api/login', b'{}') for _ in range (40)], 'the logins have no limit'
" || exit 1

# the limit is of each client: this container is in the network of the proxy, so a copy reads the client
# from its header. Many clients with a login each are not limited, and one with all of them is
compose exec -T check python3 -c "
import time, urllib.error, urllib.request
def status (client):
	request = urllib.request.Request ('http://api-1:5000/api/login', data=b'{}', headers={'X-Forwarded-For': client})
	try:
		return urllib.request.urlopen (request, timeout=10).status
	except urllib.error.HTTPError as error:
		return error.code
time.sleep (3)
assert 429 not in [status (f'10.1.0.{client}') for client in range (1, 41)], 'the clients share one limit'
assert 429 in [status ('10.2.0.1') for _ in range (40)], 'a client has no limit'
" || exit 1

# docker stop is SIGTERM: a copy that ends by itself exits with 0, one that was killed with 137
code=$(docker inspect --format '{{.State.ExitCode}}' "$(compose ps -a -q api-2)")
[ "${code}" = "0" ] || { echo "api-2 did not stop by itself: exit ${code}"; exit 1; }

echo "The deployment passed"
