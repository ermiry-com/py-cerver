#!/bin/bash
# Runs the tests of pycerver in the image of build.sh: ./run.sh [asan | wheel] [the arguments of pytest]
#
# PYTHON is the version of Python. DOCKER is the command that runs docker, for a machine that shares its places.
# BACKEND=1 only accepts io_uring and BACKEND=2 epoll, the tests check the one in use; without it cerver chooses one

PYTHON="${PYTHON:-3.14}"
DOCKER="${DOCKER:-docker}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

IMAGE="ermiry/pycerver:labs-${PYTHON}"
ARGS=(--rm --name "${CONTAINER:-pycerver-tests-${PYTHON}}" --cpus 2 --memory 4g -v "${ROOT}:/home/pycerver:ro" -e BACKEND="${BACKEND:-}")

# docker does not let a container use io_uring
if [ "${BACKEND}" == "1" ]; then
	ARGS+=(--security-opt seccomp=unconfined)
fi

# the interpreter is not instrumented: the runtime of the sanitizers is loaded first, and CPython does not release
# its memory at the end. Its allocator is the one of the system, so each object is checked
if [ "$1" == "asan" ]; then
	shift
	IMAGE="${IMAGE}-asan"
	ARGS+=(
		-e LD_PRELOAD="/opt/gcc/lib64/libasan.so.8:/opt/gcc/lib64/libubsan.so.1"
		-e ASAN_OPTIONS="detect_leaks=0:abort_on_error=1:halt_on_error=1"
		-e UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1"
		-e PYTHONMALLOC=malloc
	)
fi

if [ "$1" == "wheel" ]; then
	shift
	IMAGE="${IMAGE}-wheel"
fi

exec ${DOCKER} run "${ARGS[@]}" "${IMAGE}" pytest "$@"
