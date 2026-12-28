"""The signals that stop a cerver whose cerver_start () runs in the main thread of Python.

Python calls the handler of a signal in the main thread, once cerver_start () returns. Until then the only thing that
stopped the cerver was the interruption of its accept (), and a connection that arrives with the signal takes its place:
the signal was lost. Here a thread learns of the signal at once, by the file descriptor of signal.set_wakeup_fd (), and
stops the cerver with cerver_shutdown (). Then cerver_start () returns and the handler of the application is called.
"""

import ctypes
import os
import signal
import threading

from types import FrameType
from typing import Callable

from ..lib import libc
from ..utils.log import cerver_log_warning

__all__ = [
	"CERVER_STOP_SIGNALS", "CerverSignals", "cerver_signals_start"
]

CERVER_STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM)

# what ends the thread, no signal has this number
SIGNALS_END = 0

SIGNALS_NO_FD = -1

# more than a struct sigaction of linux and of macOS, that has its handler first
SIGACTION_SIZE = 256

libc.sigaction.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
libc.sigaction.restype = ctypes.c_int

def signals_action (number: int) -> ctypes.Array:
	"""Returns the struct sigaction of a signal."""
	action = ctypes.create_string_buffer (SIGACTION_SIZE)
	if (libc.sigaction (number, None, action)):
		raise OSError (f"The handler of the signal {number} could not be read")

	return action

def signals_action_handler (action: ctypes.Array) -> int | None:
	"""Returns the address of the handler of a struct sigaction."""
	return ctypes.c_void_p.from_buffer (action).value

class CerverSignals:
	"""The stop signals of a cerver while its cerver_start () runs in the main thread.

	Attributes:
		cerver: The cerver.
		shutdown: The function that stops it.
		handlers: The handlers of the application for the signals that are watched, by their number.
		actions: The struct sigaction that each one of them had.
		received: The signals whose handler is called once cerver_start () returned, in their order.
	"""

	def __init__ (self, cerver: int, shutdown: Callable):
		self.cerver = cerver
		self.shutdown = shutdown
		self.handlers = {}
		self.actions = {}
		self.received = []

		self.reader = SIGNALS_NO_FD
		self.writer = SIGNALS_NO_FD
		self.previous = SIGNALS_NO_FD
		self.watches = False
		self.thread = None
		self.mask = None

	def open (self) -> None:
		"""Starts to watch the signals.

		Raises:
			OSError, RuntimeError, ValueError: They can not be watched; close () still has to be called.
		"""
		# only the ones that python handles: it does not tell of the others, and they keep what they do. One that the
		# application blocked is not for this thread
		blocked = signal.pthread_sigmask (signal.SIG_BLOCK, ())
		for number in CERVER_STOP_SIGNALS:
			if (callable (signal.getsignal (number)) and (number not in blocked)):
				self.take (number)

		if (self.handlers):
			self.reader, self.writer = os.pipe ()
			os.set_blocking (self.writer, False)

			self.previous = signal.set_wakeup_fd (self.writer, warn_on_full_buffer=False)
			self.watches = True

			thread = threading.Thread (target=self.watch, name="cerver-signals", daemon=True)
			thread.start ()
			self.thread = thread

			# the threads of cerver block them too. Without it, a signal that interrupts accept () would ask for the stop
			# twice, and the second time ends the wait of a cerver that is leaving
			self.mask = signal.pthread_sigmask (signal.SIG_BLOCK, list (self.handlers))

			# one that came before its thread
			if (self.received):
				self.shutdown (self.cerver)

	def take (self, number: int) -> None:
		"""Keeps the handler of a signal and handles it. Until the end nothing raises in the main thread: a handler that
		does would skip a part of close ()."""
		action = signals_action (number)
		handler = signal.signal (number, self.receive)

		if (signals_action_handler (action) == signals_action_handler (signals_action (number))):
			self.handlers[number] = handler
			self.actions[number] = action

		# a library of C put its own on top of the one that python knows: it stays, and python is not told of the signal
		else:
			self.give (number, handler, action)

	def give (self, number: int, handler: Callable, action: ctypes.Array) -> None:
		"""Gives back a signal with what it had, also its flags (signal.siginterrupt ())."""
		signal.signal (number, handler)
		libc.sigaction (number, action, None)

	def receive (self, number: int, frame: FrameType | None) -> None:
		"""The handler of the signals in the meantime."""
		self.received.append (number)

	def watch (self) -> None:
		"""Stops the cerver with each signal, in its own thread."""
		number = None
		while (number != SIGNALS_END):
			data = os.read (self.reader, 1)
			number = data[0] if (data) else SIGNALS_END

			if (number in self.handlers):
				self.shutdown (self.cerver)

			elif ((number != SIGNALS_END) and (self.previous != SIGNALS_NO_FD)):
				self.forward (data)

	def forward (self, data: bytes) -> None:
		"""Gives another signal to who had the file descriptor, like asyncio."""
		try:
			os.write (self.previous, data)

		# it is full or it was closed, python ignores it too
		except OSError:
			pass

	def close (self) -> None:
		"""Leaves the signals as they were, also after a part of open (). After it nothing uses the cerver."""
		if (self.mask is not None):
			signal.pthread_sigmask (signal.SIG_SETMASK, self.mask)
			self.mask = None

		if (self.watches):
			signal.set_wakeup_fd (self.previous)
			self.watches = False

		if (self.thread is not None):
			os.write (self.writer, bytes ((SIGNALS_END, )))
			self.thread.join ()
			self.thread = None

		self.release ()

	def release (self) -> None:
		"""Gives back the handlers of the application and closes the pipe."""
		for number, handler in self.handlers.items ():
			self.give (number, handler, self.actions[number])

		self.handlers = {}

		for descriptor in (self.reader, self.writer):
			if (descriptor != SIGNALS_NO_FD):
				os.close (descriptor)

		self.reader = self.writer = SIGNALS_NO_FD

	def forked (self) -> None:
		"""Leaves a child process with the signals of the application: with the pipe of its parent, a SIGTERM to the child
		would stop the cerver of the parent."""
		if (self.watches):
			signal.set_wakeup_fd (self.previous)
			self.watches = False

		self.release ()

	def deliver (self) -> None:
		"""Calls the handlers of the application, as python does after cerver_start ()."""
		received, self.received = dict.fromkeys (self.received), []
		for number in received:
			signal.raise_signal (number)

# the one of the main thread, for the children that are forked in the meantime
signals_active: list = []

def signals_forked () -> None:
	while (signals_active):
		signals_active.pop ().forked ()

os.register_at_fork (after_in_child=signals_forked)

def cerver_signals_start (cerver: int, start: Callable, shutdown: Callable) -> int:
	"""Starts a cerver, and stops it with the first SIGINT or SIGTERM that the application handles in Python.

	Args:
		cerver: The cerver.
		start: The function that starts it and blocks.
		shutdown: The function that stops it.

	Returns:
		What start returned.
	"""
	# python only handles the signals in the main thread
	if (threading.current_thread () is not threading.main_thread ()):
		return start (cerver)

	signals = CerverSignals (cerver, shutdown)
	signals_active.append (signals)

	try:
		try:
			signals.open ()

		except (OSError, RuntimeError, ValueError) as error:
			signals.close ()
			cerver_log_warning (f"A signal only stops the cerver when it interrupts it: {error}".encode ("utf-8", "backslashreplace"))
			signals.deliver ()

		return start (cerver)

	finally:
		signals.close ()
		signals_active.clear ()

		signals.deliver ()
