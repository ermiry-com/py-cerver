#!/bin/bash
# Builds the test image of pycerver, with cerver from its local sources.
#
# CERVER_DIR is the tree of cerver, PYTHON the version of Python, SANITIZER=address,undefined the variant of run.sh asan,
# and WHEEL=1 the one of run.sh wheel, with the package installed.

CERVER_DIR="${CERVER_DIR:?the tree of cerver}"
PYTHON="${PYTHON:-3.14}"
SANITIZER="${SANITIZER:-}"

cd "$(dirname "$0")/.." || exit 1

TARGET=tests
VARIANT="${SANITIZER:+-asan}"
if [ -n "${WHEEL}" ]; then
	TARGET=wheel
	VARIANT=-wheel
fi

docker build --target "${TARGET}" \
	--build-context cerver="${CERVER_DIR}" \
	--build-arg SANITIZER="${SANITIZER}" --build-arg PYTHON="${PYTHON}" \
	-f tests/Dockerfile -t "ermiry/pycerver:labs-${PYTHON}${VARIANT}" .
