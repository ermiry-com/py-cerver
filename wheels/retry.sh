# retry <command>: runs a download up to three times, each one with a limit of 120 seconds
# the mirrors of a system can stop answering, and its package manager waits without a limit

retry () {
	for attempt in 1 2 3; do
		timeout -k 10 120 "$@" && return 0

		echo "retry: attempt $attempt of '$*' failed" >&2
		if [ "$attempt" -lt 3 ]; then sleep 5; fi
	done

	return 1
}
