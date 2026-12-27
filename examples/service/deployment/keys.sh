#!/bin/bash
# creates the secrets of the deployment, once: the one that signs the tokens, with another one every token of
# before is rejected, and the key of who reads the metrics

set -e -o pipefail

cd "$(dirname "$0")"

# only its owner enters the folder; the files can be read, for the user of the service inside its container
mkdir -p keys
chmod 700 keys

for name in jwt metrics; do
	if [ -s "keys/${name}.key" ]; then
		echo "keys/${name}.key already exists"
		continue
	fi

	# complete or not at all: a part of a secret is never left as the secret
	head -c 64 /dev/urandom | base64 | tr -d '\n' > "keys/${name}.key.new"
	[ -s "keys/${name}.key.new" ]
	chmod 644 "keys/${name}.key.new"
	mv "keys/${name}.key.new" "keys/${name}.key"

	echo "Created keys/${name}.key"
done
