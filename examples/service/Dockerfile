# the image of the service, over the one of the examples (./examples.sh, cerver and pycerver)
# build it from the root of the repository: docker build -f examples/service/Dockerfile -t ermiry/pycerver-notes:latest .

ARG BASE=ermiry/pycerver:examples

FROM ${BASE}

WORKDIR /home/pycerver

COPY ./examples/service/requirements.txt ./examples/service/requirements.txt
RUN pip install --no-cache-dir -r examples/service/requirements.txt

# the secret of the tokens is not copied: .dockerignore leaves the keys of the deployment out of every build
COPY ./examples/service ./examples/service

# the service does not need root, and it only listens on a port above 1024
RUN useradd --system --no-create-home notes
USER notes

ENV PYTHONPATH=/home/pycerver
ENV PYTHONUNBUFFERED=1

CMD ["python3", "examples/service/main.py"]
