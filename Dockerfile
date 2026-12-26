ARG CERVER_VERSION=2.1b-40

ARG RUNTIME_DEPS='libssl3t64 libcurl4t64'

FROM gcc:16.2 AS builder

ARG RUNTIME_DEPS
RUN apt-get update && apt-get install -y ca-certificates ${RUNTIME_DEPS}

# cerver
ARG CERVER_VERSION
RUN mkdir /opt/cerver && cd /opt/cerver \
    && wget -q https://github.com/ermiry/cerver/archive/${CERVER_VERSION}.zip \
    && unzip ${CERVER_VERSION}.zip \
    && cd cerver-${CERVER_VERSION} \
    && make clean \
    && make TYPE=production CURL=1 -j4

############
FROM python:3.14.10-slim-trixie

ARG RUNTIME_DEPS
RUN apt-get update && apt-get install -y ${RUNTIME_DEPS}

# libssl
# COPY --from=builder /usr/lib/x86_64-linux-gnu/libssl.so.1.1 /usr/lib/x86_64-linux-gnu/
# COPY --from=builder /usr/lib/x86_64-linux-gnu/libcrypto.so.1.1 /usr/lib/x86_64-linux-gnu/

# cerver
ARG CERVER_VERSION
COPY --from=builder /opt/cerver/cerver-${CERVER_VERSION}/bin/libcerver.so /usr/local/lib/
COPY --from=builder /opt/cerver/cerver-${CERVER_VERSION}/include/cerver /usr/local/include/cerver

# pycerver
WORKDIR /home/pycerver
COPY pyproject.toml README.md LICENSE ./
COPY cerver cerver
RUN pip install --no-cache-dir . && rm -rf ./*

CMD ["/bin/bash"]
