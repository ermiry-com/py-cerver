#!/bin/bash
# builds the wheel of this machine with libcerver inside, runs in a manylinux_2_34 image from the root of the repository
# usage: wheels/build.sh [output directory]     CERVER_DIR=<sources of cerver> skips the download
set -euo pipefail

OUTPUT="${1:-wheelhouse}"
CERVER_VERSION="$(cat wheels/cerver.txt)"
WORK="$(mktemp -d)"
MAXIMUM_GLIBC="2.34"
BUNDLED_LICENSE="MIT AND Apache-2.0 AND BSD-2-Clause AND BSD-3-Clause AND MPL-2.0 AND 0BSD"
PYTHON="${PYTHON:-/opt/python/cp312-cp312/bin/python}"

# the library never stays in the tree, a later build would take it
trap 'rm -rf cerver/bundled build pycerver.egg-info "$WORK"' EXIT

# the mirrors of the system can stop answering, and dnf waits without a limit
if [ ! -f /usr/include/openssl/ssl.h ]; then
	for attempt in 1 2 3; do
		timeout -k 10 120 dnf install -y -q openssl-devel && break

		if [ "$attempt" = 3 ]; then
			echo "build: openssl-devel could not be installed" >&2; exit 1
		fi

		echo "build: attempt $attempt to install openssl-devel failed, trying again" >&2
		sleep 5
	done
fi

SOURCES="$WORK/cerver-${CERVER_VERSION}"
if [ -n "${CERVER_DIR:-}" ]; then
	# a copy, the tree of the caller is not touched
	cp -r "$CERVER_DIR" "$SOURCES"
else
	curl -fsSL -o "$WORK/cerver.tar.gz" "https://github.com/ermiry/cerver/archive/${CERVER_VERSION}.tar.gz"
	echo "$(cat wheels/cerver.sha256)  $WORK/cerver.tar.gz" | sha256sum -c - > /dev/null
	tar xzf "$WORK/cerver.tar.gz" -C "$WORK"
fi

make -C "$SOURCES" clean > /dev/null
make -C "$SOURCES" TYPE=production CC=gcc -j "$(nproc)" > "$WORK/make.log" 2>&1 || { tail -40 "$WORK/make.log"; exit 1; }

LIBRARY="$SOURCES/bin/libcerver.so"
strip --strip-unneeded "$LIBRARY"

# the ones that are linked with -l cerver ask for the library by this name
patchelf --set-soname libcerver.so "$LIBRARY"
if [ "$(patchelf --print-soname "$LIBRARY")" != "libcerver.so" ]; then
	echo "build: libcerver does not have its SONAME" >&2; exit 1
fi

# only the libraries that every system has: the C library, and the OpenSSL 3 that the package asks for
NEEDED="$(patchelf --print-needed "$LIBRARY" | grep -vE '^(libc\.so\.6|libm\.so\.6|libssl\.so\.3|libcrypto\.so\.3|ld-linux[-a-z0-9_]*\.so\.[0-9])$' || true)"
if [ -n "$NEEDED" ]; then
	echo "build: libcerver needs libraries that the package does not bring: $NEEDED" >&2; exit 1
fi

# the OpenSSL and the glibc of the oldest systems must be enough
objdump -T "$LIBRARY" > "$WORK/symbols.txt"
if grep -o 'OPENSSL_[0-9][0-9.]*' "$WORK/symbols.txt" | sort -u | grep -v '^OPENSSL_3\.0\.0$'; then
	echo "build: libcerver needs symbols of an OpenSSL newer than the 3.0" >&2; exit 1
fi
NEWEST_GLIBC="$(grep -o 'GLIBC_[0-9.]*' "$WORK/symbols.txt" | sed 's/GLIBC_//' | sort -V | tail -1)"
if [ "$(printf '%s\n%s\n' "$NEWEST_GLIBC" "$MAXIMUM_GLIBC" | sort -V | tail -1)" != "$MAXIMUM_GLIBC" ]; then
	echo "build: libcerver needs glibc $NEWEST_GLIBC" >&2; exit 1
fi

# the version that the library says, not the one that was asked for
cat > "$WORK/version.c" <<'SOURCE'
#include <stdio.h>
#include <cerver/version.h>
int main (void) { (void) printf ("%s\n", cerver_version_get ()); return 0; }
SOURCE
gcc -D _GNU_SOURCE -I "$SOURCES/include" "$WORK/version.c" -L "$SOURCES/bin" -l cerver -o "$WORK/version"
BUILT_VERSION="$(LD_LIBRARY_PATH="$SOURCES/bin" "$WORK/version")"
if [ "$BUILT_VERSION" != "$CERVER_VERSION" ]; then
	echo "build: the sources are of cerver $BUILT_VERSION, wheels/cerver.txt asks for $CERVER_VERSION" >&2; exit 1
fi

rm -rf cerver/bundled build
mkdir -p cerver/bundled
install -m 755 "$LIBRARY" cerver/bundled/libcerver.so
install -m 644 "$SOURCES/NOTICE" "$SOURCES/LICENSE.md" "$SOURCES/thirdparty.md" cerver/bundled/
# the notices that the licenses of the code inside cerver ask for, its thirdparty.md does not have all of them
install -m 644 wheels/licenses/thirdparty.txt wheels/licenses/modp_b64.txt wheels/licenses/MPL-2.0.txt cerver/bundled/
printf '%s\n' "$BUILT_VERSION" > cerver/bundled/version.txt

"$PYTHON" -m pip install -q --root-user-action ignore build==1.6.1 wheel==0.48.0 auditwheel==6.8.2
"$PYTHON" -m build --wheel --outdir "$WORK/dist" > "$WORK/build.log" 2>&1 || { tail -40 "$WORK/build.log"; exit 1; }

# the compiled package has the licenses of cerver and of the code that it includes, the source one only its own
"$PYTHON" -m wheel unpack -d "$WORK/unpacked" "$WORK"/dist/*.whl > /dev/null
INFO="$(echo "$WORK"/unpacked/*/*.dist-info)"
sed -i "s/^License-Expression: MIT\$/License-Expression: $BUNDLED_LICENSE/" "$INFO/METADATA"
mkdir -p "$INFO/licenses/cerver/bundled"
for name in MPL-2.0.txt modp_b64.txt thirdparty.txt thirdparty.md LICENSE.md NOTICE; do
	cp "cerver/bundled/$name" "$INFO/licenses/cerver/bundled/$name"
	sed -i "/^License-File: LICENSE\$/a License-File: cerver/bundled/$name" "$INFO/METADATA"
done
if [ "$(grep -c '^License-File: ' "$INFO/METADATA")" != "7" ] || ! grep -q "^License-Expression: $BUNDLED_LICENSE\$" "$INFO/METADATA"; then
	echo "build: the licenses of cerver are not in the metadata of the wheel" >&2; exit 1
fi
rm "$WORK"/dist/*.whl
"$PYTHON" -m wheel pack -d "$WORK/dist" "$WORK"/unpacked/* > /dev/null

# the library is loaded with ctypes, so one wheel serves every version of Python
"$PYTHON" -m wheel tags --python-tag py3 --abi-tag none --remove "$WORK"/dist/*.whl > /dev/null

mkdir -p "$OUTPUT/probe"
rm -f "$OUTPUT"/*.whl
"$PYTHON" -m auditwheel repair --exclude libssl.so.3 --exclude libcrypto.so.3 --wheel-dir "$OUTPUT" "$WORK"/dist/*.whl

# the probes of wheels/check.sh: a library that needs libcerver.so by its name, and one that is older than any cerver
gcc -D _GNU_SOURCE -shared -fPIC -I "$SOURCES/include" wheels/probe/needs.c -L cerver/bundled -l cerver -o "$OUTPUT/probe/libneeds.so"
gcc -shared -fPIC -x c /dev/null -o "$OUTPUT/probe/libold.so"

ls -l "$OUTPUT"
