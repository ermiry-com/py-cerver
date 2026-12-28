# syntax=docker/dockerfile:1
# the test image of pycerver: cerver and the extension, compiled from their local sources with the sanitizer of the
# variant. The package is mounted by run.sh, so only a change of native.c, of cerver or of this file needs a build
# build with --build-context cerver=<path> (see build.sh)

ARG SANITIZER=''
ARG PYTHON='3.14'

FROM python:${PYTHON}-slim-trixie AS python

FROM gcc:16.2 AS builder

ARG SANITIZER

RUN apt-get update && apt-get install -y libssl-dev zlib1g-dev && apt-get clean

COPY --from=cerver . /opt/cerver
RUN cd /opt/cerver \
	&& make clean > /dev/null \
	&& make TYPE=test SANITIZER=${SANITIZER} ZLIB=1 -j2 > /tmp/make.log 2>&1 || (tail -n 40 /tmp/make.log; exit 1)
RUN cp /opt/cerver/bin/libcerver.so /usr/local/lib/

COPY --from=python /usr/local/include/ /opt/python/
COPY cerver/native.c /opt/native/native.c
RUN gcc -D _GNU_SOURCE -std=gnu11 -O2 -g -Wall -Wextra -Werror -Wno-missing-field-initializers \
	-Wno-cast-function-type ${SANITIZER:+-fsanitize=${SANITIZER} -fno-omit-frame-pointer} \
	-I /opt/cerver/include -isystem $(echo /opt/python/python3*) \
	-shared -fPIC /opt/native/native.c -o /opt/native/native.so

# the package as it is installed, compiled with the tools of its own python
FROM python:${PYTHON}-trixie AS wheel-builder

COPY --from=builder /opt/cerver/include /opt/cerver/include
COPY . /opt/pycerver
RUN cd /opt/pycerver && CERVER_INCLUDE=/opt/cerver/include pip wheel --no-deps -w /opt/wheel .

############
FROM python:${PYTHON}-slim-trixie AS tests

RUN apt-get update && apt-get install -y libssl3t64 zlib1g curl && apt-get clean

# the runtime of the sanitizers, loaded with LD_PRELOAD by run.sh asan
COPY --from=builder /usr/local/lib64 /opt/gcc/lib64
RUN echo "/opt/gcc/lib64" > /etc/ld.so.conf.d/gcc.conf && ldconfig

COPY tests/requirements.txt /opt/requirements.txt
RUN pip install --no-cache-dir -r /opt/requirements.txt

COPY --from=builder /usr/local/lib/libcerver.so /usr/local/lib/
COPY --from=builder /opt/native/native.so /opt/native/

ENV PYTHONPATH=/opt/package
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# the package goes next to its extension, the tree that is mounted is never written
COPY tests/entry.sh /opt/entry.sh
ENTRYPOINT ["bash", "/opt/entry.sh"]
CMD ["pytest"]

############
FROM tests AS wheel

COPY --from=wheel-builder /opt/wheel /opt/wheel
RUN pip install --no-cache-dir --no-deps /opt/wheel/*.whl

ENV WHEEL=1
ENV PYTHONPATH=
