# the image that runs the blocks of the guide: the tests image of pycerver, with what the chapters use
# build it from the root of the repository, after tests/build.sh:
#	docker build -f guide/Dockerfile -t ermiry/pycerver:guide .

ARG BASE=ermiry/pycerver:tests

FROM ${BASE}

RUN apt-get update && apt-get install -y curl jq && apt-get clean

COPY examples/service/requirements.txt /tmp/service.txt
COPY guide/requirements.txt /tmp/guide.txt
RUN pip install --no-cache-dir -r /tmp/service.txt -r /tmp/guide.txt
