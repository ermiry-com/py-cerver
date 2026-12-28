#!/bin/bash
# puts the package with its extension together, and runs what it is given in the tests

mkdir -p /opt/package
cp -r /home/pycerver/examples /home/pycerver/tests /opt/package/ || exit 1

# the image of the wheel already has the package installed
if [ -z "${WHEEL}" ]; then
	cp -r /home/pycerver/cerver /opt/package/ && cp /opt/native/native.so /opt/package/cerver/ || exit 1
fi

cd /opt/package/tests || exit 1
exec "$@"
