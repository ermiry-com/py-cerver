"""A files cerver of the e2e tier: it saves the files that its clients upload.

Usage: uploads.py <address> <port> <uploads path> <min receive rate> <offset of the data of a cerver>

pycerver has no getter of the FileCerver of a cerver, so its place in the structure comes from the probe of the tests.

An app packet shortens the receive timeout of the connections, so a slow client is cut in a couple of seconds.
"""

import os
import socket
import struct
import sys
from ctypes import c_void_p

from cerver import CERVER_TYPE_FILES, CERVER_HANDLER_TYPE_THREADS
from cerver import cerver_create, cerver_run, cerver_set_bind_address, cerver_set_app_handlers
from cerver import cerver_set_handler_type, cerver_set_reusable_address_flags, cerver_set_thpool_n_threads
from cerver import cerver_init, cerver_end
from cerver import handler_create, handler_set_direct_handle, HandlerMethod
from cerver.callbacks import callback_wrap
from cerver.core import file_cerver_set_min_receive_rate, file_cerver_set_uploads_path
from cerver.network import PROTOCOL_TCP

UPLOADS_NAME = b"pycerver-uploads"
UPLOADS_THREADS = 2
UPLOADS_CONNECTION_QUEUE = 16

# the seconds and the microseconds of a timeval, a file waits 4 times for it
RECEIVE_TIMEOUT = struct.pack ("ll", 0, 500000)

def timeout_shorten (packet: int) -> None:
	"""Sets the timeout of every connected socket of the process."""
	for name in os.listdir ("/proc/self/fd"):
		try:
			connection = socket.socket (fileno=os.dup (int (name)))

		except OSError:
			continue

		try:
			connection.getpeername ()
			connection.setsockopt (socket.SOL_SOCKET, socket.SO_RCVTIMEO, RECEIVE_TIMEOUT)

		except OSError:
			pass

		finally:
			connection.close ()

def main () -> int:
	address, path = sys.argv[1], sys.argv[3]
	port, min_receive_rate, data_offset = int (sys.argv[2]), int (sys.argv[4]), int (sys.argv[5])

	cerver_init ()

	cerver = cerver_create (CERVER_TYPE_FILES, UPLOADS_NAME, port, PROTOCOL_TCP, False, UPLOADS_CONNECTION_QUEUE)

	cerver_set_bind_address (cerver, address.encode ("utf-8"))
	cerver_set_thpool_n_threads (cerver, UPLOADS_THREADS)
	cerver_set_handler_type (cerver, CERVER_HANDLER_TYPE_THREADS)
	cerver_set_reusable_address_flags (cerver, True)

	file_cerver = c_void_p.from_address (cerver + data_offset).value
	file_cerver_set_uploads_path (file_cerver, path.encode ("utf-8"))
	file_cerver_set_min_receive_rate (file_cerver, min_receive_rate)

	handler = handler_create (callback_wrap (timeout_shorten, HandlerMethod))
	handler_set_direct_handle (handler, True)
	cerver_set_app_handlers (cerver, handler, None)

	result = cerver_run (cerver)

	cerver_end ()

	return result

if __name__ == "__main__":
	sys.exit (main ())
