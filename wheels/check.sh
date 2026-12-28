#!/bin/bash
# installs the wheel in a clean system without a compiler and checks it, runs inside the image as root
# usage: wheels/check.sh <wheel> <directory of the probes>
set -eu

WHEEL="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
PROBES="$(cd "$2" && pwd)"
HERE="$(cd "$(dirname "$0")" && pwd)"

. "$HERE/retry.sh"

if ! command -v python3 > /dev/null 2>&1 || ! python3 -m venv --help > /dev/null 2>&1 || ! python3 -c 'import ensurepip' 2> /dev/null; then
	if command -v apt-get > /dev/null 2>&1; then
		export DEBIAN_FRONTEND=noninteractive
		# without the option, an index that was not downloaded is only a warning
		retry apt-get update -qq -o APT::Update::Error-Mode=any
		# only the download has a limit: a dpkg that is cut can not go on
		retry apt-get install -y -qq --download-only python3 python3-venv > /dev/null
		apt-get install -y -qq python3 python3-venv > /dev/null
	else
		retry dnf install -y -q python3 python3-pip > /dev/null
	fi
fi

if command -v gcc > /dev/null 2>&1 || command -v cc > /dev/null 2>&1; then
	echo "check: the system has a compiler, it is not a clean one" >&2; exit 1
fi

python3 -m venv /tmp/venv
/tmp/venv/bin/pip install -q "$WHEEL"

cd /tmp

# a system with a newer OpenSSL: the error says what to install, and with it the package works
if ! /tmp/venv/bin/python -c 'import ctypes; ctypes.CDLL ("libssl.so.3")' 2> /dev/null; then
	if /tmp/venv/bin/python -c 'import cerver' 2> /tmp/openssl.log; then
		echo "check: cerver was imported without the OpenSSL 3" >&2; exit 1
	fi
	grep -q 'needs the OpenSSL 3 of the system' /tmp/openssl.log || { cat /tmp/openssl.log >&2; exit 1; }
	echo "check: ok, without the OpenSSL 3 the error says what to install"
	if ! command -v dnf > /dev/null 2>&1; then
		echo "check: the system has no OpenSSL 3 and this check does not know its package" >&2; exit 1
	fi
	retry dnf install -y -q openssl3-libs > /dev/null
fi

/tmp/venv/bin/python "$HERE/check.py" "$PROBES"
