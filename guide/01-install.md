# 1. Install

pycerver is a Python package over [cerver](https://github.com/ermiry/cerver), a C library that it
loads when it is imported. The compiled package has the library inside, so there is nothing to
compile.

## The compiled package

It needs Linux in `x86_64` or `aarch64` with glibc 2.34 or newer (Debian 12, Ubuntu 22.04 and the
ones after them), and Python 3.10 or newer. As root, or with `sudo` in front of each command, get
the tools that this guide uses:

<!-- guide: script install -->
```bash
apt-get update
apt-get install -y git curl jq python3-venv
```

`curl` and `jq` are not for pycerver: the next chapters use them to send requests.

Install it in a virtual environment: the Python of a system does not let `pip` change it. **Activate
it in every terminal that you open,** with the second line:

<!-- guide: script install -->
```bash
python3 -m venv venv
. venv/bin/activate
```

Download the package of your machine from the release, with the sums of its files, and check that
it is the file that was published before you install it. The name of the file has the version without
its dash:

<!-- guide: script install -->
```bash
VERSION=1.2b-37
RELEASE=https://github.com/ermiry-com/py-cerver/releases/download/$VERSION
PACKAGE=pycerver-${VERSION/-/}-py3-none-manylinux_2_34_$(uname -m).whl

curl -sSfLO $RELEASE/$PACKAGE
curl -sSfLO $RELEASE/SHA256SUMS
sha256sum -c SHA256SUMS --ignore-missing

pip install ./$PACKAGE
```

Check that the package loads its library:

<!-- guide: script install -->
```bash
python3 -c "from cerver import version; print (version)"
```

It prints the version of pycerver, like `{'id': '1.2b-37', ..., 'cerver': '2.1b-41'}`. Its `cerver` is
the oldest cerver that this pycerver works with, that is also for cerver 2.1; the one inside the
package is in the file `cerver/bundled/version.txt` of where it was installed.

What to know about the compiled package:

- **It uses the OpenSSL 3 of the system,** so its security fixes arrive with the ones of the
  system. Debian, Ubuntu and the images of Python already have it. Fedora 45 needs
  `dnf install openssl3-libs`. Without it, the import fails and its error says what to install.
- **Its responses are not compressed:** its cerver is built without zlib. A service that needs
  gzip uses a cerver compiled from its sources, below.
- **It has no remote authentication:** its cerver is built without libcurl, and `http_auth_request ()`
  always returns 1. A service that asks another one who its client is uses a cerver compiled from
  its sources with `CURL=1`.
- **A cerver that you installed is used first:** the one in the variable `CERVER_LIBRARY`, then
  `/usr/local/lib/libcerver.so`, then the ones of the system linker, and the one of the package
  last.
- `pip install pycerver` may give another version: [PyPI](https://pypi.org/project/pycerver/) does
  not have every one.

## The repository

The guide runs the complete service of the examples, so clone the repository in the version that
you installed, next to the files that you will write:

<!-- guide: script install -->
```bash
git clone --depth 1 --branch $VERSION https://github.com/ermiry-com/py-cerver
```

From here, the guide supposes a folder with `py-cerver/` inside, and that your own files, like
`app.py`, go in that folder and its commands run from it.

## From the sources

To compile cerver yourself, for another system or with other options, it takes a C compiler and
the headers of OpenSSL:

<!-- guide: script sources -->
```bash
apt-get update
apt-get install -y build-essential wget libssl-dev python3-venv

CERVER=2.1b-41
wget -q -O cerver.tar.gz https://github.com/ermiry/cerver/archive/$CERVER.tar.gz
tar xzf cerver.tar.gz
make -C cerver-$CERVER -j4
make -C cerver-$CERVER install
ldconfig
```

For `http_auth_request ()`, install `libcurl4-openssl-dev` too and add `CURL=1` to **both** `make`
commands, because the second one links the library again; for responses with gzip, `zlib1g-dev` and
`ZLIB=1`, also in both.

The compile takes a minute or two and writes a line for each file. It leaves `libcerver.so` in
`/usr/local/lib` and its headers in `/usr/local/include/cerver`. Then install pycerver from the
tag of its version, that has no library inside:

<!-- guide: script sources -->
```bash
python3 -m venv venv
. venv/bin/activate

VERSION=1.2b-37
pip install https://github.com/ermiry-com/py-cerver/archive/refs/tags/$VERSION.tar.gz
python3 -c "from cerver import version; print (version)"
```

If the import fails with a library that was not found, cerver is not in `/usr/local/lib` or
`ldconfig` did not run. If it says that the cerver is older than the one it needs, an old
`libcerver.so` is still installed: the [README of the repository](../README.md) has a table with
the cerver of each pycerver.

## With Docker

The image of the examples has cerver, pycerver and the examples. From the root of the repository:

<!-- guide: script image -->
```bash
docker build -t ermiry/pycerver:examples -f Dockerfile.examples .
docker run --rm ermiry/pycerver:examples python3 -c "from cerver import version; print (version)"
```

The deployment of [chapter 6](06-deploy.md) is built over this image.

Next: [the first route](02-first-route.md).
